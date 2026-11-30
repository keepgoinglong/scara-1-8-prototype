# -*- coding: utf-8 -*-
"""dxfout.py -- 用 ezdxf 输出合法 DXF（R2010，UTF-8，含完整 TABLES）"""
import ezdxf
from ezdxf.enums import TextEntityAlignment


def emit_dxf(path, prims, layer_widths=None):
    """prims: ('line',x1,y1,x2,y2,layer) / ('text',x,y,h,s,layer,align,rot)"""
    layer_widths = layer_widths or {}
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4        # mm
    doc.header["$MEASUREMENT"] = 1

    # 中文字体样式（AutoCAD 中文版可正确显示）
    if "CN" not in doc.styles:
        doc.styles.add("CN", font="simsun.ttc")

    for name, lw in layer_widths.items():
        if name not in doc.layers:
            lay = doc.layers.add(name)
            # DXF lineweight 单位 1/100 mm，取整到有效值
            lay.dxf.lineweight = int(round(lw * 100))

    msp = doc.modelspace()
    for p in prims:
        if p[0] == "line":
            _, x1, y1, x2, y2, lay = p
            msp.add_line((x1, y1), (x2, y2), dxfattribs={"layer": lay})
        else:
            _, x, y, h, s, lay, al, rot = p
            t = msp.add_text(s, dxfattribs={"layer": lay, "height": h,
                                            "rotation": rot, "style": "CN"})
            align = {"center": TextEntityAlignment.BOTTOM_CENTER,
                     "right": TextEntityAlignment.BOTTOM_RIGHT,
                     "left": TextEntityAlignment.BOTTOM_LEFT}.get(
                         al, TextEntityAlignment.BOTTOM_LEFT)
            t.set_placement((x, y), align=align)

    doc.saveas(path)
    return path


def verify(path):
    """重新打开校验，返回 (实体数, 图层数)"""
    doc = ezdxf.readfile(path)
    msp = doc.modelspace()
    n_line = sum(1 for e in msp if e.dxftype() == "LINE")
    n_text = sum(1 for e in msp if e.dxftype() == "TEXT")
    return n_line, n_text, len(doc.layers)
