"""Generate the C++ data files of the KAN/LUT head from a lut-kan v2 export (C3-03).

Reads the four layer NPZ files and the reference vectors, checks them against
contract v2 (C3-02 r2), and writes two pairs of files into the output folder:

  kan_tables.h / kan_tables.cpp    LUT tables, FP16 metadata, edge coefficients, knots
  kan_vectors.h / kan_vectors.cpp  input vectors (ids and 64 features each)

Usage (from c3-03/):
  F0 (public):
    python tools/gen_headers.py --lut-dir ../c3-02/results/lut \
        --vectors ../c3-02/results/reference_vectors.json --out lib/kan_data_f0 --model-id F0 \
        --lut-index ../c3-02/results/lut_manifest.json
  M-hist (private inputs and outputs, all under the git-ignored private/):
    python tools/gen_headers.py --lut-dir ../private/c3-02/lut \
        --vectors ../private/c3-02/reference_vectors_mhist.json --out ../private/c3-03/kan_data_mhist \
        --model-id M-hist --lut-index ../c3-02/results/checkpoint/checkpoint_summary.json \
        --vectors-index ../c3-02/results/checkpoint/reference_vectors_mhist_index.json

--lut-index checks the content hash of every layer against the C3-02 r2 record;
--vectors-index checks the SHA-256 of the vectors file and its ids against the r2 index.

The output depends only on the inputs (no dates), so regenerating must give a clean git diff.
"""

import argparse
import hashlib
import json
import zlib
from pathlib import Path

import numpy as np

# Contract v2 (lut-kan 0041397), as fixed in C3-02 r2.
EXPECTED_META = {
    "format_version": 2,
    "L": 16,
    "interp": "linear",
    "boundary_mode": "closed",
    "oob_behavior": "zero",
    "value_representation": "spline_component",
    "base_kind": "silu",
    "sample_grid": "endpoint_inclusive",
    "dtype": "uint8",
    "scheme": "asymmetric",
    "qmin": 0,
    "qmax": 255,
}
N_KNOTS = 12  # grid 5, k 3 -> 11 segments
NPZ_ARRAYS = ("knots", "q_table", "scale", "y_min", "edge_base_scale", "edge_spline_scale", "edge_out_scale")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def content_hash(arrays):
    """Same function as C3-02 (build_reference.py, checkpoint_head.py): names, dtypes, shapes and bytes."""
    h = hashlib.sha256()
    for name in sorted(arrays):
        a = np.ascontiguousarray(arrays[name])
        h.update(f"{name}|{a.dtype.str}|{a.shape}|".encode())
        h.update(a.tobytes())
    return h.hexdigest()


def scalar(npz, key):
    value = npz[key][()]
    return value.item() if hasattr(value, "item") else value


def check_meta(npz, name):
    for key, expected in EXPECTED_META.items():
        actual = scalar(npz, key)
        if actual != expected:
            raise ValueError(f"{name}: {key} = {actual!r}, contract v2 requires {expected!r}")


def load_layer(path, n_in, n_out):
    """Load one layer, hash its export arrays and reorder every per-edge array to [i][j]."""
    with np.load(path, allow_pickle=False) as z:
        check_meta(z, path.name)
        export_hash = content_hash({name: z[name] for name in NPZ_ARRAYS})
        knots = z["knots"]
        q, scale, y_min = z["q_table"], z["scale"], z["y_min"]
        coefs = [z["edge_base_scale"], z["edge_spline_scale"], z["edge_out_scale"]]

        n_edges = n_in * n_out
        L = int(scalar(z, "L"))
        K = N_KNOTS - 1
        checks = [
            (knots.dtype == np.float32 and knots.shape == (N_KNOTS,), "knots must be float32[12]"),
            (bool(np.all(np.diff(knots) > 0)), "knots must be strictly increasing"),
            (q.dtype == np.uint8 and q.shape == (n_edges, K, L), f"q_table must be uint8[{n_edges},{K},{L}]"),
            (scale.dtype == np.float16 and scale.shape == (n_edges, K), "scale must be float16[E,K]"),
            (y_min.dtype == np.float16 and y_min.shape == (n_edges, K), "y_min must be float16[E,K]"),
        ]
        checks += [(c.dtype == np.float32 and c.shape == (n_edges,), "edge coefficients must be float32[E]")
                   for c in coefs]
        for ok, message in checks:
            if not ok:
                raise ValueError(f"{path.name}: {message} (widths {n_in}->{n_out})")

        # Export order: edge e = j*IN + i (lut-kan PyKANSingleLayerAdapter.extract_edges).
        # Engine order: [i][j], so the inner loop over outputs reads contiguous memory.
        def to_ij(a):
            return np.ascontiguousarray(a.reshape((n_out, n_in) + a.shape[1:]).swapaxes(0, 1))

        layer = {
            "knots": knots.copy(),
            "q": to_ij(q),
            "scale_f16": to_ij(scale).view(np.uint16),
            "ymin_f16": to_ij(y_min).view(np.uint16),
            "coef_base": to_ij(coefs[0]),
            "coef_spline": to_ij(coefs[1]),
            "coef_out": to_ij(coefs[2]),
        }

        # The reordering must map [i][j] back to export edge j*IN + i. Pairs with i != j only:
        # a symmetric pair cannot tell the right order from the transposed one.
        for i, j in [(0, 1), (n_in - 1, 0), (1, n_out - 1), (n_in // 2, n_out // 3)]:
            if i == j:
                continue
            e = j * n_in + i
            assert np.array_equal(layer["q"][i, j], q[e])
            assert layer["scale_f16"][i, j, 3] == scale[e, 3].view(np.uint16)
            assert layer["coef_base"][i, j] == coefs[0][e]
        return layer, export_hash


def f32_literal(value):
    """Exact C++ literal of a float32: 9 significant digits always round-trip."""
    v = np.float32(value)
    if np.isnan(v):
        return "NAN"
    if np.isinf(v):
        return "INFINITY" if v > 0 else "-INFINITY"
    text = format(float(v), ".9g")
    if not any(c in text for c in ".e"):
        text += ".0"  # "1" -> "1.0", "-0" -> "-0.0": "1f" is not a valid literal
    if np.float32(text).view(np.uint32) != v.view(np.uint32):
        raise AssertionError(f"float32 literal {text} does not round-trip")
    return text + "f"


def c_values(array, per_line):
    flat = array.reshape(-1)
    if flat.dtype == np.float32:
        items = [f32_literal(v) for v in flat]
    elif flat.dtype == np.uint16:
        items = [f"0x{int(v):04X}" for v in flat]
    else:
        items = [str(int(v)) for v in flat]
    lines = [", ".join(items[k:k + per_line]) for k in range(0, len(items), per_line)]
    return "    " + ",\n    ".join(lines)


def le_bytes(array):
    """Bytes as stored in memory on the PC and on the ESP32-C3 (both little-endian)."""
    return array.astype(array.dtype.newbyteorder("<"), copy=False).tobytes()


C_TYPES = {"float32": "float", "uint8": "std::uint8_t", "uint16": "std::uint16_t"}
FIELDS = [  # name in the dict, C++ suffix, size expression, layout comment
    ("knots", "KNOTS", "K + 1", "[t], shared by every edge of the layer"),
    ("q", "Q", "{p}IN * {p}OUT * K * L", "[i][j][k][r], index ((i*OUT + j)*K + k)*L + r"),
    ("scale_f16", "SCALE_F16", "{p}IN * {p}OUT * K", "[i][j][k], FP16 bit patterns"),
    ("ymin_f16", "YMIN_F16", "{p}IN * {p}OUT * K", "[i][j][k], FP16 bit patterns"),
    ("coef_base", "COEF_BASE", "{p}IN * {p}OUT", "[i][j], pykan scale_base (w_b)"),
    ("coef_spline", "COEF_SPLINE", "{p}IN * {p}OUT", "[i][j], pykan scale_sp (w_s)"),
    ("coef_out", "COEF_OUT", "{p}IN * {p}OUT", "[i][j], pykan mask (m)"),
]
PER_LINE = {"knots": 4, "q": 16, "scale_f16": 11, "ymin_f16": 11}


def header_banner(model_id, sources):
    lines = [
        "// GENERATED FILE - do not edit. Produced by c3-03/tools/gen_headers.py.",
        f"// Model: {model_id}. Export: lut-kan v2 (contract C3-02 r2).",
        "// Sources (SHA-256):",
    ]
    lines += [f"//   {name}  {digest}" for name, digest in sources]
    lines.append("// Edges reordered from export order e = j*IN + i to [i][j] (input-major).")
    return "\n".join(lines) + "\n"


def write_tables(out, model_id, widths, layers, sources):
    total = sum(a.nbytes for layer in layers for a in layer.values())
    h = [header_banner(model_id, sources), "#ifndef KAN_TABLES_H", "#define KAN_TABLES_H", "",
         "#include <cstddef>", "#include <cstdint>", "", "namespace kan_data {", "",
         f'constexpr const char* MODEL_ID = "{model_id}";',
         f"constexpr std::size_t N_LAYERS = {len(layers)};",
         f"constexpr std::size_t K = {N_KNOTS - 1};  // segments per edge",
         f"constexpr std::size_t L = {EXPECTED_META['L']};  // samples per segment, both ends included",
         f"constexpr std::size_t TABLE_BYTES = {total};  // all arrays below", ""]
    cpp = [header_banner(model_id, sources), '#include "kan_tables.h"', "", "namespace kan_data {", ""]
    info = []
    for l, layer in enumerate(layers):
        p = f"L{l}_"
        h += [f"// Layer {l}: {widths[l]} -> {widths[l + 1]}",
              f"constexpr std::size_t {p}IN = {widths[l]};",
              f"constexpr std::size_t {p}OUT = {widths[l + 1]};"]
        for key, suffix, size, comment in FIELDS:
            array = layer[key]
            ctype = C_TYPES[str(array.dtype)]
            name = f"{p}{suffix}"
            dims = size.format(p=p)
            h.append(f"extern const {ctype} {name}[{dims}];  // {comment}")
            cpp += [f"const {ctype} {name}[{dims}] = {{", c_values(array, PER_LINE.get(key, 6)), "};", ""]
            info.append((name, array.nbytes, zlib.crc32(le_bytes(array))))
        h.append("")
    h += ["// Integrity data: the firmware recomputes each CRC-32 (zlib polynomial) from flash.",
          "struct TableInfo {", "    const char* name;", "    const void* data;", "    std::size_t bytes;",
          "    std::uint32_t crc32;", "};", f"constexpr std::size_t N_TABLES = {len(info)};",
          "extern const TableInfo TABLES[N_TABLES];", "", "}  // namespace kan_data", "",
          "#endif  // KAN_TABLES_H", ""]
    cpp.append("const TableInfo TABLES[N_TABLES] = {")
    cpp += [f'    {{"{n}", {n}, {b}u, 0x{c:08X}u}},' for n, b, c in info]
    cpp += ["};", "", "}  // namespace kan_data", ""]
    (out / "kan_tables.h").write_text("\n".join(h), encoding="utf-8", newline="\n")
    (out / "kan_tables.cpp").write_text("\n".join(cpp), encoding="utf-8", newline="\n")
    return total, info


def write_vectors(out, model_id, vectors, dim, sources):
    ids = [v["id"] for v in vectors]
    x = np.array([v["x"] for v in vectors], dtype=np.float32)
    if x.shape != (len(ids), dim) or len(set(ids)) != len(ids):
        raise ValueError(f"vectors: expected unique ids and {dim} features each")
    h = [header_banner(model_id, sources), "#ifndef KAN_VECTORS_H", "#define KAN_VECTORS_H", "",
         "#include <cstddef>", "", "namespace kan_data {", "",
         f"constexpr std::size_t N_VECTORS = {len(ids)};",
         f"constexpr std::size_t VECTOR_DIM = {dim};",
         "extern const char* const VECTOR_IDS[N_VECTORS];",
         "extern const float VECTOR_X[N_VECTORS * VECTOR_DIM];  // [n][i]", "",
         "}  // namespace kan_data", "", "#endif  // KAN_VECTORS_H", ""]
    cpp = [header_banner(model_id, sources), '#include "kan_vectors.h"', "",
           "#include <cmath>  // NAN, INFINITY for the non-finite test inputs", "",
           "namespace kan_data {", "", "const char* const VECTOR_IDS[N_VECTORS] = {"]
    cpp += [f'    "{i}",' for i in ids]
    cpp += ["};", "", "const float VECTOR_X[N_VECTORS * VECTOR_DIM] = {"]
    for vid, row in zip(ids, x):
        cpp += [f"    // {vid}", c_values(row, 4) + ","]
    cpp += ["};", "", "}  // namespace kan_data", ""]
    (out / "kan_vectors.h").write_text("\n".join(h), encoding="utf-8", newline="\n")
    (out / "kan_vectors.cpp").write_text("\n".join(cpp), encoding="utf-8", newline="\n")
    return len(ids), int(np.sum(~np.isfinite(x).all(axis=1)))


def check_lut_index(index_path, hashes):
    """Compare the content hash of each layer with the C3-02 r2 record (F0 manifest or M-hist summary)."""
    data = json.loads(index_path.read_text(encoding="utf-8"))
    entries = data.get("lut_layers") or data.get("layers") or []
    expected = {int(e["layer"]): e["content_sha256"] for e in entries}
    for l, actual in enumerate(hashes):
        if expected.get(l) != actual:
            raise ValueError(f"layer {l}: content hash {actual[:12]}... differs from {index_path.name} "
                             f"({str(expected.get(l))[:12]}...)")
    print(f"LUT content hashes: {len(hashes)}/{len(hashes)} layers match {index_path.name}")


def check_vectors_index(index_path, vectors_path, ids):
    """Compare the SHA-256 and the ids of the vectors file with the C3-02 r2 index."""
    data = json.loads(index_path.read_text(encoding="utf-8"))
    actual = sha256(vectors_path)
    if actual != data["private_file_sha256"]:
        raise ValueError(f"{vectors_path.name}: SHA-256 {actual} differs from the r2 index "
                         f"{data['private_file_sha256']}")
    index_ids = [v["id"] for v in data["vectors"]]
    if index_ids != ids:
        raise ValueError(f"{vectors_path.name}: ids differ from the r2 index")
    print(f"vectors file SHA-256 {actual} matches {index_path.name}; {len(ids)} ids match")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lut-dir", type=Path, required=True, help="folder with layer0.npz ... layer3.npz")
    ap.add_argument("--vectors", type=Path, required=True, help="reference_vectors JSON (F0 or M-hist)")
    ap.add_argument("--out", type=Path, required=True, help="output folder, e.g. lib/kan_data_f0")
    ap.add_argument("--model-id", required=True, help="F0 or M-hist")
    ap.add_argument("--widths", default="64,24,16,8,2")
    ap.add_argument("--expected-bytes", type=int, default=479040, help="total of all arrays (C3-02 r2, §7)")
    ap.add_argument("--lut-index", type=Path, help="C3-02 record with the content hash of each layer")
    ap.add_argument("--vectors-index", type=Path, help="C3-02 index with the SHA-256 and ids of the vectors file")
    args = ap.parse_args()

    widths = [int(w) for w in args.widths.split(",")]
    paths = [args.lut_dir / f"layer{l}.npz" for l in range(len(widths) - 1)]
    loaded = [load_layer(p, widths[l], widths[l + 1]) for l, p in enumerate(paths)]
    layers = [layer for layer, _ in loaded]
    if args.lut_index is not None:
        check_lut_index(args.lut_index, [h for _, h in loaded])
    if any(not np.array_equal(layers[0]["knots"], layer["knots"]) for layer in layers):
        print("note: the layers have different knots (each layer uses its own)")

    reference = json.loads(args.vectors.read_text(encoding="utf-8"))
    if args.vectors_index is not None:
        check_vectors_index(args.vectors_index, args.vectors, [v["id"] for v in reference["vectors"]])
    width_in_ref = reference.get("fixture", {}).get("width")
    if width_in_ref is not None and list(width_in_ref) != widths:
        raise ValueError(f"widths {widths} differ from the reference file {width_in_ref}")

    sources = [(p.name, sha256(p)) for p in paths] + [(args.vectors.name, sha256(args.vectors))]
    args.out.mkdir(parents=True, exist_ok=True)
    total, info = write_tables(args.out, args.model_id, widths, layers, sources)
    if total != args.expected_bytes:
        raise ValueError(f"tables total {total} B, expected {args.expected_bytes} B")
    n_vec, n_bad = write_vectors(args.out, args.model_id, reference["vectors"], widths[0], sources)

    for l in range(len(layers)):
        layer_bytes = sum(b for n, b, _ in info if n.startswith(f"L{l}_"))
        print(f"layer {l}: {widths[l]:>2} -> {widths[l + 1]:<2} {layer_bytes:>8} B")
    print(f"tables: {len(info)} arrays, {total} B (expected {args.expected_bytes} B)")
    print(f"vectors: {n_vec} ({n_bad} with non-finite inputs)")
    print(f"written to {args.out}")


if __name__ == "__main__":
    try:
        main()
    except (AssertionError, KeyError, OSError, ValueError) as exc:
        raise SystemExit(f"FAIL: {exc}")
