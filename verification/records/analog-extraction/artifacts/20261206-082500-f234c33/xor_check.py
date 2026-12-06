"""Independent stream comparison through klayout.db (no klt code involved).

usage: python xor_check.py <a.gds> <b.gds>

1. dbu, top-cell name, cell-name sets, per-cell bbox
2. top-cell-flattened per-layer shape count / area / Boolean XOR area
3. per cell (non-recursive): own shapes XOR per layer, instance list, text list

Exit 0 only when every comparison is equal; 3 otherwise.
"""
import sys
import pya


def load(path):
    ly = pya.Layout()
    ly.read(path)
    return ly


def cell_texts(cell, layer_index):
    out = []
    if layer_index is not None:
        for shape in cell.shapes(layer_index).each():
            if shape.is_text():
                text = shape.text
                out.append((text.string, text.x, text.y, int(text.trans.rot), text.trans.is_mirror()))
    return sorted(out)


def main():
    a_path, b_path = sys.argv[1], sys.argv[2]
    la, lb = load(a_path), load(b_path)
    ta, tb = la.top_cell(), lb.top_cell()
    ok = True
    print(f"A = {a_path}")
    print(f"B = {b_path}")
    print("klayout.db " + (pya.__version__ if hasattr(pya, "__version__") else "n/a"))
    dbu_equal = la.dbu == lb.dbu
    print(f"dbu: A={la.dbu} B={lb.dbu} equal={dbu_equal}")
    print(f"top cell: A={ta.name} B={tb.name} equal={ta.name == tb.name}")
    ok &= dbu_equal and ta.name == tb.name
    names_a = sorted(c.name for c in la.each_cell())
    names_b = sorted(c.name for c in lb.each_cell())
    print(f"cells: A={len(names_a)} B={len(names_b)} name sets equal={names_a == names_b}")
    ok &= names_a == names_b
    if names_a != names_b:
        only_a = sorted(set(names_a) - set(names_b))
        only_b = sorted(set(names_b) - set(names_a))
        print(f"cells only in A: {len(only_a)} {only_a[:10]}")
        print(f"cells only in B: {len(only_b)} {only_b[:10]}")
        print("RESULT: DIFFERENT")
        sys.exit(3)
    bbox_diff = [n for n in names_a if la.cell(n).dbbox() != lb.cell(n).dbbox()]
    print(f"cells whose dbbox differs: {len(bbox_diff)} {bbox_diff[:10]}")
    ok &= not bbox_diff

    keys = sorted(
        {(la.get_info(i).layer, la.get_info(i).datatype) for i in range(la.layers())}
        | {(lb.get_info(i).layer, lb.get_info(i).datatype) for i in range(lb.layers())}
    )
    print(f"layers present (layer/datatype): {len(keys)}")
    print("2. top-cell-flattened per-layer comparison")
    print("   layer      shapes A   shapes B         area A         area B       XOR area")
    total_xor = 0
    for layer, datatype in keys:
        ia = la.find_layer(layer, datatype)
        ib = lb.find_layer(layer, datatype)
        ra = pya.Region(ta.begin_shapes_rec(ia)) if ia is not None else pya.Region()
        rb = pya.Region(tb.begin_shapes_rec(ib)) if ib is not None else pya.Region()
        xor_area = (ra ^ rb).area()
        total_xor += xor_area
        ok &= xor_area == 0 and ra.count() == rb.count() and ra.area() == rb.area()
        print(f"   {layer:>3}/{datatype:<4} {ra.count():>10} {rb.count():>10} {ra.area():>15} {rb.area():>15} {xor_area:>14}")
    print(f"   total XOR area over all layers (dbu^2): {total_xor}")
    ok &= total_xor == 0

    print("3. per-cell, non-recursive comparison (own shapes, instances, texts)")
    content_diff, order_only, inst_total, text_total = [], 0, 0, 0
    for name in names_a:
        ca, cb = la.cell(name), lb.cell(name)
        same, order_same = True, True
        for layer, datatype in keys:
            ia = la.find_layer(layer, datatype)
            ib = lb.find_layer(layer, datatype)
            sa = pya.Region(ca.shapes(ia)) if ia is not None else pya.Region()
            sb = pya.Region(cb.shapes(ib)) if ib is not None else pya.Region()
            if (sa ^ sb).area() != 0:
                same = False
            txa, txb = cell_texts(ca, ia), cell_texts(cb, ib)
            text_total += len(txa)
            if txa != txb:
                same = False
        ia_inst = [f"{i.trans}:{i.cell.name}" for i in ca.each_inst()]
        ib_inst = [f"{i.trans}:{i.cell.name}" for i in cb.each_inst()]
        inst_total += len(ia_inst)
        if sorted(ia_inst) != sorted(ib_inst):
            same = False
        if ia_inst != ib_inst:
            order_same = False
        if not same:
            content_diff.append(name)
        elif not order_same:
            order_only += 1
    print(f"   instances compared: {inst_total}   texts compared (per side): {text_total}")
    print(f"   cells whose shape/instance/text CONTENT differs: {len(content_diff)} {content_diff[:10]}")
    print(f"   cells identical in content but differing in instance emission order: {order_only}")
    ok &= not content_diff
    print(f"RESULT: {'EQUAL' if ok else 'DIFFERENT'}")
    sys.exit(0 if ok else 3)


main()
