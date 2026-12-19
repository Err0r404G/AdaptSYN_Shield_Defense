#!/usr/bin/env python3
"""
Build the 12-slide AdaptSYN-Shield Defense PowerPoint (.pptx)
following the exact presentation guideline:
  1. Introduction
  2. Literature Review
  3. Methodology / Proposed System (a. Scenario, b. Flowchart)
  4. Algorithm Comparison vs. Other Paper (SF-DaM)
  5. Analysis (4 Charts + Summary Table)
  6. Conclusion & Q&A
"""

import os
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CHARTS_DIR = os.path.join(BASE_DIR, "charts")
OUT_PPTX = os.path.join(BASE_DIR, "AdaptSYN_Shield_Defense.pptx")

# Color Palette
NAVY = RGBColor(0x0D, 0x1B, 0x2A)
NAVY_LIGHT = RGBColor(0x1B, 0x2E, 0x45)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
CARD_BG = RGBColor(0xF8, 0xFA, 0xFC)
CARD_ALT = RGBColor(0xEF, 0xF6, 0xFF)
BORDER = RGBColor(0xCB, 0xD5, 0xE1)
TEXT_DARK = RGBColor(0x0F, 0x17, 0x2A)
TEXT_BODY = RGBColor(0x33, 0x41, 0x55)
TEXT_MUTED = RGBColor(0x64, 0x74, 0x8B)
TEXT_ON_DARK = RGBColor(0xF1, 0xF5, 0xF9)
TEXT_MUTED_DARK = RGBColor(0x94, 0xA3, 0xB8)

TEAL = RGBColor(0x1B, 0x9E, 0x77)      # AdaptSYN-Shield
TEAL_BG = RGBColor(0xEC, 0xFD, 0xF5)
ORANGE = RGBColor(0xD9, 0x5F, 0x02)    # SF-DaM Baseline
ORANGE_BG = RGBColor(0xFF, 0xF7, 0xED)
PURPLE = RGBColor(0x75, 0x70, 0xB3)    # No Defense
RED_ACCENT = RGBColor(0xDC, 0x26, 0x26)
RED_BG = RGBColor(0xFE, 0xF2, 0xF2)

FONT_MAIN = "Segoe UI"
SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)
TOTAL_SLIDES = 12


def new_prs():
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    return prs


def set_bg(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(slide, left, top, width, height, fill_color, border_color=None, border_pt=0.75, rounded=False):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, left, top, width, height)
    if rounded:
        shp.adjustments[0] = 0.05
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill_color
    if border_color is not None:
        shp.line.color.rgb = border_color
        shp.line.width = Pt(border_pt)
    else:
        shp.line.fill.background()
    return shp


def add_flow_box(slide, left, top, width, height, title, subtitle="", fill_color=CARD_BG,
                 border_color=NAVY_LIGHT, title_color=NAVY, sub_color=TEXT_BODY, shape_type=MSO_SHAPE.ROUNDED_RECTANGLE):
    shp = slide.shapes.add_shape(shape_type, left, top, width, height)
    if shape_type == MSO_SHAPE.ROUNDED_RECTANGLE:
        shp.adjustments[0] = 0.08
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill_color
    shp.line.color.rgb = border_color
    shp.line.width = Pt(1.2)
    tf = shp.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.06)
    tf.margin_right = Inches(0.06)
    tf.margin_top = Inches(0.04)
    tf.margin_bottom = Inches(0.04)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r1 = p.add_run()
    r1.text = title
    r1.font.name = FONT_MAIN
    r1.font.size = Pt(11.5)
    r1.font.bold = True
    r1.font.color.rgb = title_color
    if subtitle:
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.CENTER
        r2 = p2.add_run()
        r2.text = subtitle
        r2.font.name = FONT_MAIN
        r2.font.size = Pt(9.5)
        r2.font.color.rgb = sub_color
    return shp


def add_arrow(slide, left, top, width, height, direction="right", color=NAVY_LIGHT):
    shape_map = {
        "right": MSO_SHAPE.RIGHT_ARROW,
        "down": MSO_SHAPE.DOWN_ARROW,
        "left": MSO_SHAPE.LEFT_ARROW,
    }
    arr = slide.shapes.add_shape(shape_map[direction], left, top, width, height)
    arr.fill.solid()
    arr.fill.fore_color.rgb = color
    arr.line.fill.background()
    return arr


def add_textbox(slide, left, top, width, height, text="", font_size=14, bold=False,
                color=TEXT_BODY, align=PP_ALIGN.LEFT, font_name=FONT_MAIN, valign=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.06)
    tf.margin_right = Inches(0.06)
    tf.margin_top = Inches(0.04)
    tf.margin_bottom = Inches(0.04)
    if text:
        p = tf.paragraphs[0]
        p.alignment = align
        run = p.add_run()
        run.text = text
        run.font.name = font_name
        run.font.size = Pt(font_size)
        run.font.bold = bold
        run.font.color.rgb = color
    return tb


def add_bullets(tf, items, font_size=13.5, color=TEXT_BODY, space_after=6, first_para=True):
    for idx, item in enumerate(items):
        p = tf.paragraphs[0] if (idx == 0 and first_para) else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.2
        if isinstance(item, tuple):
            lead, rest = item
            r1 = p.add_run()
            r1.text = f"• {lead} "
            r1.font.name = FONT_MAIN
            r1.font.size = Pt(font_size)
            r1.font.bold = True
            r1.font.color.rgb = TEXT_DARK
            r2 = p.add_run()
            r2.text = rest
            r2.font.name = FONT_MAIN
            r2.font.size = Pt(font_size)
            r2.font.bold = False
            r2.font.color.rgb = color
        else:
            r = p.add_run()
            r.text = f"• {item}"
            r.font.name = FONT_MAIN
            r.font.size = Pt(font_size)
            r.font.color.rgb = color


def add_header(slide, category, title, slide_num):
    set_bg(slide, WHITE)
    add_rect(slide, Inches(0), Inches(0), SLIDE_W, Inches(0.08), TEAL)
    add_textbox(slide, Inches(0.65), Inches(0.24), Inches(9.5), Inches(0.28),
                category.upper(), font_size=10, bold=True, color=TEAL)
    add_textbox(slide, Inches(0.65), Inches(0.50), Inches(11.8), Inches(0.55),
                title, font_size=24, bold=True, color=NAVY)
    add_rect(slide, Inches(0.65), Inches(1.10), Inches(12.03), Inches(0.02), BORDER)
    add_textbox(slide, Inches(0.65), Inches(7.08), Inches(9.5), Inches(0.3),
                "AdaptSYN-Shield  |  SDN TCP SYN Flood Mitigation",
                font_size=9.5, color=TEXT_MUTED)
    add_textbox(slide, Inches(11.5), Inches(7.08), Inches(1.18), Inches(0.3),
                f"{slide_num} / {TOTAL_SLIDES}",
                font_size=9.5, bold=True, color=TEXT_MUTED, align=PP_ALIGN.RIGHT)


def add_picture_fit(slide, img_path, left, top, max_w, max_h):
    with Image.open(img_path) as im:
        w_px, h_px = im.size
    aspect = w_px / h_px
    box_aspect = max_w / max_h
    if aspect > box_aspect:
        w = max_w
        h = max_w / aspect
    else:
        h = max_h
        w = max_h * aspect
    x = left + (max_w - w) / 2
    y = top + (max_h - h) / 2
    slide.shapes.add_picture(img_path, x, y, width=w, height=h)


def build_deck():
    prs = new_prs()
    blank = prs.slide_layouts[6]

    # ---------------------------------------------------------
    # SLIDE 1: Title Slide
    # ---------------------------------------------------------
    s1 = prs.slides.add_slide(blank)
    set_bg(s1, NAVY)
    add_rect(s1, Inches(0), Inches(0), Inches(0.22), SLIDE_H, TEAL)
    add_textbox(s1, Inches(0.85), Inches(1.05), Inches(10.0), Inches(0.35),
                "SDN SECURITY RESEARCH DEFENSE", font_size=12, bold=True, color=TEAL)
    add_textbox(
        s1, Inches(0.85), Inches(1.50), Inches(11.5), Inches(1.85),
        "AdaptSYN-Shield: A Three-Phase Adaptive, Zero-Polling, and Anti-TCAM-Bloat Framework for TCP SYN Flood Mitigation in SDN",
        font_size=32, bold=True, color=WHITE,
    )
    add_rect(s1, Inches(0.85), Inches(3.60), Inches(2.2), Inches(0.06), TEAL)
    add_textbox(
        s1, Inches(0.85), Inches(3.90), Inches(11.2), Inches(0.85),
        "Protecting SDN control planes and switch TCAM tables against spoofed floods, distributed botnets, and legitimate flash crowds.",
        font_size=17, color=TEXT_MUTED_DARK,
    )
    add_rect(s1, Inches(0.85), Inches(5.10), Inches(11.5), Inches(1.55), NAVY_LIGHT, BORDER, 0.5, rounded=True)
    add_textbox(s1, Inches(1.15), Inches(5.28), Inches(10.9), Inches(0.45),
                "Authors:  Sakib Sadman  •  Razoanur Rahman  •  Rahatul Islam Ratul",
                font_size=16, bold=True, color=TEXT_ON_DARK)
    add_textbox(s1, Inches(1.15), Inches(5.85), Inches(10.9), Inches(0.45),
                "Testbed:  Ubuntu 22.04.5 LTS  |  Python 3.10.12  |  Mininet 2.3.0  |  Open vSwitch 2.17.12 (OpenFlow 1.0)  |  POX",
                font_size=12.5, color=TEXT_MUTED_DARK)

    # ---------------------------------------------------------
    # SLIDE 2: 1. Introduction
    # ---------------------------------------------------------
    s2 = prs.slides.add_slide(blank)
    add_header(s2, "1 • Introduction", "Problem Motivation & Research Objectives", 2)

    add_textbox(s2, Inches(0.65), Inches(1.28), Inches(12.0), Inches(0.55),
                "The OpenFlow control/data-plane split exposes both controller CPU and switch TCAM tables to TCP SYN floods across three distinct operational threats:",
                font_size=14.5, color=TEXT_BODY)

    cards_s2 = [
        ("1. IP-Spoofed Floods → TCAM Bloat", ORANGE, ORANGE_BG, [
            ("Threat:", "Single attacker sends ~1,000 SYNs/s with forged source IPs."),
            ("Failure:", "Per-IP blacklist rules grow linearly with forged IPs."),
            ("Evidence:", "SF-DaM hits 28,925 flow entries in 60s on switch s4."),
        ]),
        ("2. Botnet Floods → CPU Saturation", PURPLE, CARD_BG, [
            ("Threat:", "Botnet hosts use real ARP-bound MAC/IP identities."),
            ("Failure:", "Bypasses static spoof checks; floods controller Packet-In."),
            ("Evidence:", "No Defense hits 99.2% CPU & drops HTTP survival to 35.0%."),
        ]),
        ("3. Flash Crowds → False Positives", TEAL, TEAL_BG, [
            ("Threat:", "Legitimate clients generate bursts of completed handshakes."),
            ("Failure:", "Static thresholds (K=20) block benign users without validation."),
            ("Evidence:", "SF-DaM blocks all 4 legit clients (1.7% HTTP 200 success)."),
        ]),
    ]
    for i, (ctitle, accent, bgc, items) in enumerate(cards_s2):
        left = Inches(0.65 + i * 4.10)
        add_rect(s2, left, Inches(1.98), Inches(3.85), Inches(3.65), bgc, BORDER, 0.75, rounded=True)
        add_rect(s2, left, Inches(1.98), Inches(3.85), Inches(0.10), accent)
        add_textbox(s2, left + Inches(0.18), Inches(2.20), Inches(3.5), Inches(0.50),
                    ctitle, font_size=15, bold=True, color=NAVY)
        tb = add_textbox(s2, left + Inches(0.18), Inches(2.80), Inches(3.5), Inches(2.70))
        add_bullets(tb.text_frame, items, font_size=12.5, space_after=8)

    add_rect(s2, Inches(0.65), Inches(5.85), Inches(12.03), Inches(0.95), CARD_ALT, BORDER, 0.75, rounded=True)
    add_textbox(s2, Inches(0.85), Inches(5.98), Inches(11.6), Inches(0.70),
                "Objective: Design a lightweight OpenFlow 1.0 controller that achieves (1) O(1) spoof-shield TCAM footprint, (2) zero active switch polling, and (3) zero false positives during legitimate flash crowds.",
                font_size=13.5, bold=True, color=NAVY)

    # ---------------------------------------------------------
    # SLIDE 3: 2. Literature Review
    # ---------------------------------------------------------
    s3 = prs.slides.add_slide(blank)
    add_header(s3, "2 • Literature Review", "Taxonomy of Existing SDN SYN Flood Defenses & Gaps", 3)

    rows_s3 = [
        ["Study / System", "Paradigm / Mechanism", "Zero Polling", "O(1) Spoof Shield", "Flash-Crowd Safe", "Primary Limitation"],
        ["Setitra et al. (2024) / Jain (2024)", "SDN DDoS Surveys", "N/A", "N/A", "Discussed", "Taxonomy only; no implementation"],
        ["Haque et al. (2025)", "ML (RF, XGB, SVC, KNN, MLP)", "Depends", "No", "Dataset-bound", "Offline training & feature overhead"],
        ["SF-DaM (Rabed et al., 2026)", "Spoof check + K=20 + polling", "No (2.0s)", "No (per-IP)", "No (1.7% pass)", "TCAM bloat & flash-crowd FPs"],
        ["SLICOTS (Mohammadi, 2017)", "Half-open TCP tracking", "Partial", "No (per-host)", "Limited", "Rule growth under spoofing"],
        ["SYN-Guard / OPERETTA", "Controller SYN-ACK proxy", "Yes", "Partial", "Handshake", "Per-connection proxy overhead"],
        ["DOCUS (Shalini, 2022)", "Modified CUSUM + 3-tier ML", "Partial", "No", "Yes", "Multi-tier ML activation cost"],
        ["ProDetect / AEGIS", "Proactive / controller auth", "Partial", "No / Partial", "Limited", "No 2-rule shield or Trust Token"],
        ["AdaptSYN-Shield (Ours)", "Whitelist-First + EWMA + γ", "Yes (0 polls)", "Yes (2 rules)", "Yes (100.0%)", "OF 1.0 lacks TCP flag match"],
    ]
    tbl_shape = s3.shapes.add_table(len(rows_s3), 6, Inches(0.65), Inches(1.30), Inches(12.03), Inches(5.45))
    tbl = tbl_shape.table
    col_ws = [Inches(2.45), Inches(2.55), Inches(1.25), Inches(1.50), Inches(1.55), Inches(2.73)]
    for idx, w in enumerate(col_ws):
        tbl.columns[idx].width = w

    for r_i, row in enumerate(rows_s3):
        for c_i, val in enumerate(row):
            cell = tbl.cell(r_i, c_i)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if r_i == 0:
                cell.fill.fore_color.rgb = NAVY
                txt_col, is_b = WHITE, True
            elif r_i == len(rows_s3) - 1:
                cell.fill.fore_color.rgb = TEAL_BG
                txt_col, is_b = NAVY, True
            else:
                cell.fill.fore_color.rgb = WHITE if r_i % 2 == 1 else CARD_BG
                txt_col, is_b = TEXT_BODY, (c_i == 0)
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if c_i in (0, 1, 5) else PP_ALIGN.CENTER
            run = p.add_run()
            run.text = val
            run.font.name = FONT_MAIN
            run.font.size = Pt(11)
            run.font.bold = is_b
            run.font.color.rgb = txt_col

    # ---------------------------------------------------------
    # SLIDE 4: 3. Methodology / Proposed System - (a) Scenario
    # ---------------------------------------------------------
    s4 = prs.slides.add_slide(blank)
    add_header(s4, "3 • Methodology & Proposed System (a. Scenario)", "Mininet / OVS / POX Testbed & Traffic Scenarios", 4)

    add_rect(s4, Inches(0.65), Inches(1.35), Inches(5.80), Inches(5.40), CARD_BG, BORDER, 0.75, rounded=True)
    add_textbox(s4, Inches(0.88), Inches(1.52), Inches(5.3), Inches(0.40),
                "Topology: SDNBenchmarkTopo (OpenFlow 1.0)", font_size=16, bold=True, color=NAVY)
    tb_topo = add_textbox(s4, Inches(0.88), Inches(2.02), Inches(5.35), Inches(4.55))
    add_bullets(tb_topo.text_frame, [
        ("Core Switch (s1):", "Tree root connecting 3 OVS 2.17.12 edge switches (s2–s4)."),
        ("Edge s2 (Victim + Users):", "h1 (10.0.0.1 HTTP server, port 80), h2–h3 legitimate clients."),
        ("Edge s3 (Users):", "h4–h6 legitimate clients."),
        ("Edge s4 (Mixed + Attackers):", "h7–h9 legitimate clients; h10–h12 attacker hosts."),
        ("Controllers (127.0.0.1:6633):", "No Defense (l2_learning), SF-DaM (K=20, 2s poll), AdaptSYN-Shield."),
        ("Warmup:", "pingAll() populates ARP/MAC/Phase-1 bindings before each 60-tick run."),
    ], font_size=13, space_after=9)

    scenarios = [
        ("Scenario A: Spoofed SYN Flood (spoofed)", TEAL,
         "h10 runs hping3 -S --rand-source -p 80 -i u1000 (~1,000 forged SYNs/s); h2 probes HTTP GET every 1s."),
        ("Scenario B: Distributed Botnet Flood (botnet)", ORANGE,
         "h10, h11, h12 run hping3 -S -p 80 -i u2000 (~500 SYNs/s each, ~1,500 SYNs/s total); h5 probes HTTP every 1s."),
        ("Scenario C: Legitimate Flash Crowd (flashcrowd)", PURPLE,
         "h2–h5 run ApacheBench (ab -n 200 -c 10) with real completed handshakes; h2 probes HTTP every 1s."),
    ]
    for i, (stitle, scol, sdesc) in enumerate(scenarios):
        top = Inches(1.35 + i * 1.86)
        add_rect(s4, Inches(6.75), top, Inches(5.93), Inches(1.66), WHITE, BORDER, 0.75, rounded=True)
        add_rect(s4, Inches(6.75), top, Inches(0.12), Inches(1.66), scol)
        add_textbox(s4, Inches(7.02), top + Inches(0.14), Inches(5.5), Inches(0.38),
                    stitle, font_size=14.5, bold=True, color=NAVY)
        add_textbox(s4, Inches(7.02), top + Inches(0.58), Inches(5.5), Inches(0.95),
                    sdesc, font_size=12.5, color=TEXT_BODY)

    # ---------------------------------------------------------
    # SLIDE 5: 3. Methodology / Proposed System - (b) Flowchart
    # ---------------------------------------------------------
    s5 = prs.slides.add_slide(blank)
    add_header(s5, "3 • Methodology & Proposed System (b. Flowchart)", "AdaptSYN-Shield Three-Phase Control-Plane Flowchart", 5)

    # Row 1: Packet-In -> ARP/Non-TCP -> Pure SYN -> Phase 1 Spoof Check -> Packet-Out
    add_flow_box(s5, Inches(0.65), Inches(1.45), Inches(2.00), Inches(1.05),
                 "Packet-In Event", "L2 MAC Learn\n(dpid, port)", NAVY, NAVY, WHITE, TEXT_ON_DARK)
    add_arrow(s5, Inches(2.72), Inches(1.85), Inches(0.36), Inches(0.25), "right", NAVY_LIGHT)

    add_flow_box(s5, Inches(3.15), Inches(1.45), Inches(2.25), Inches(1.05),
                 "ARP / Non-TCP?", "Yes: Bind (MAC,IP)\nif |MACs|<=1 & Prio 100", CARD_ALT, NAVY_LIGHT)
    add_arrow(s5, Inches(5.47), Inches(1.85), Inches(0.36), Inches(0.25), "right", NAVY_LIGHT)

    add_flow_box(s5, Inches(5.90), Inches(1.45), Inches(2.45), Inches(1.05),
                 "Phase 1: Spoof Check", "Pure SYN not in B(d,p)\non edge port?", ORANGE_BG, ORANGE, NAVY)
    add_arrow(s5, Inches(8.42), Inches(1.85), Inches(0.36), Inches(0.25), "right", TEAL)

    add_flow_box(s5, Inches(8.85), Inches(1.45), Inches(3.83), Inches(1.05),
                 "Legitimate SYN / SYN-ACK", "Count r_h++ at home(h), track 4-tuple,\nforward via Packet-Out (ACK -> Prio 200)", TEAL_BG, TEAL, NAVY)

    # Down arrow from Phase 1 Spoof Check -> 2-Rule Shield
    add_arrow(s5, Inches(6.95), Inches(2.58), Inches(0.30), Inches(0.38), "down", ORANGE)
    add_textbox(s5, Inches(7.28), Inches(2.58), Inches(1.60), Inches(0.32),
                "Spoof > 5/s", font_size=10, bold=True, color=ORANGE)

    add_flow_box(s5, Inches(5.25), Inches(3.02), Inches(3.75), Inches(1.05),
                 "O(1) 2-Rule Spoof Shield", "Prio 350 ALLOW (bound tuple -> CTRL)\nPrio 300 DROP (other TCP, idle=60s)", RED_BG, RED_ACCENT, RED_ACCENT, TEXT_DARK)

    # Divider label for 1s Tick (Phases 2 & 3)
    add_rect(s5, Inches(0.65), Inches(4.32), Inches(12.03), Inches(0.03), BORDER)
    add_textbox(s5, Inches(0.65), Inches(4.42), Inches(12.0), Inches(0.32),
                "EVERY 1.0s CONTROL TICK (ZERO SWITCH POLLING — PHASES 2 & 3)",
                font_size=11, bold=True, color=NAVY)

    # Row 2: 1s Tick -> Phase 2 EWMA -> Phase 3 Passive Handshake -> Outcomes
    add_flow_box(s5, Inches(0.65), Inches(4.85), Inches(2.45), Inches(1.25),
                 "Phase 2: EWMA Check", "r_h <= K_t ?\nK_t = max(15, mu + 3*sigma)", CARD_ALT, NAVY_LIGHT)
    add_arrow(s5, Inches(3.16), Inches(5.35), Inches(0.34), Inches(0.25), "right", NAVY_LIGHT)

    add_flow_box(s5, Inches(3.56), Inches(4.85), Inches(2.60), Inches(1.25),
                 "Phase 3: Handshake γ", "r_h > K_t: compute\nγ = ACKs / max(SYNs, 1)", ORANGE_BG, ORANGE)
    add_arrow(s5, Inches(6.22), Inches(5.35), Inches(0.34), Inches(0.25), "right", TEAL)

    add_flow_box(s5, Inches(6.62), Inches(4.85), Inches(2.65), Inches(1.25),
                 "γ >= 0.30 (Benign Burst)", "Grant 10s Trust Token\n& update EWMA baseline", TEAL_BG, TEAL, TEAL, TEXT_DARK)
    add_arrow(s5, Inches(9.33), Inches(5.35), Inches(0.34), Inches(0.25), "right", RED_ACCENT)

    add_flow_box(s5, Inches(9.73), Inches(4.85), Inches(2.95), Inches(1.25),
                 "γ < 0.30: 2s Probation", "Still < 0.30 after 2s?\nPrio 400 DROP (30→60→120s)", RED_BG, RED_ACCENT, RED_ACCENT, TEXT_DARK)

    add_textbox(s5, Inches(0.65), Inches(6.28), Inches(12.0), Inches(0.55),
                "Key Property: Normal hosts (r_h <= K_t) update EWMA and experience zero delay; attackers never poison K_t.",
                font_size=12, bold=True, color=TEXT_BODY)

    # ---------------------------------------------------------
    # SLIDE 6: 4. Algorithm Comparison vs. Other Paper (SF-DaM)
    # ---------------------------------------------------------
    s6 = prs.slides.add_slide(blank)
    add_header(s6, "4 • Algorithm Comparison", "AdaptSYN-Shield vs. SF-DaM (Rabed et al., 2026) — Why Ours Performs Better", 6)

    cmp_rows = [
        ["Algorithmic Dimension", "SF-DaM Baseline (Rabed et al., 2026)", "AdaptSYN-Shield (Proposed)", "Measured Impact (Real CSVs)"],
        ["Spoofed IP Mitigation", "Installs 1 DROP rule per forged IP\n→ O(N) TCAM growth", "Whitelist-First 2-Rule Shield/port\n→ O(1) TCAM (Prio 350 + Prio 300)", "-99.48% mean flows (80.02 vs 15,404)\n3 steady lines vs 28,925 peak"],
        ["Rate Thresholding", "Fixed static threshold K = 20 SYNs/s\n(no traffic adaptation)", "Adaptive EWMA K_t = max(15, μ+3σ)\nupdated only on benign windows", "Adapts to traffic baseline;\npoison-proof against floods"],
        ["Switch Telemetry", "Active ofp_flow_stats_request\npolling every 2.0s", "Zero polling (0 requests/s);\npassive 4-tuple ACK tracking", "-41.82% spoofed latency;\n-90.02% flash crowd CPU"],
        ["Burst & Flash Crowd\nHandling", "Immediate hard block at SYN #21;\nno grace window or trust token", "Passive γ = ACKs/SYNs + 2s probation\n+ 10s Trust Token (γ ≥ 0.30)", "100.0% vs 1.7% flash crowd\nHTTP 200 (+98.3 pp, 0 FPs)"],
        ["Botnet Mitigation", "Immediate per-IP DROP (30s/60s)\n(138.10 ms latency, 0.08% CPU)", "2s probation → Prio 400 graduated\nDROP (30s → 60s → 120s)", "100.0% HTTP 200 survival\n(-81.84% latency vs No Defense)"],
    ]
    t6_shape = s6.shapes.add_table(len(cmp_rows), 4, Inches(0.65), Inches(1.32), Inches(12.03), Inches(5.45))
    t6 = t6_shape.table
    w6 = [Inches(2.15), Inches(3.35), Inches(3.45), Inches(3.08)]
    for idx, w in enumerate(w6):
        t6.columns[idx].width = w

    for r_i, row in enumerate(cmp_rows):
        for c_i, val in enumerate(row):
            cell = t6.cell(r_i, c_i)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if r_i == 0:
                cell.fill.fore_color.rgb = NAVY
                col, b = WHITE, True
            elif c_i == 2:
                cell.fill.fore_color.rgb = TEAL_BG
                col, b = NAVY, True
            elif c_i == 3:
                cell.fill.fore_color.rgb = CARD_ALT
                col, b = NAVY, True
            else:
                cell.fill.fore_color.rgb = WHITE if r_i % 2 == 1 else CARD_BG
                col, b = TEXT_BODY, (c_i == 0)
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT
            run = p.add_run()
            run.text = val
            run.font.name = FONT_MAIN
            run.font.size = Pt(11.5)
            run.font.bold = b
            run.font.color.rgb = col

    # ---------------------------------------------------------
    # SLIDE 7: 5. Analysis - Chart 1 (TCAM Bloat)
    # ---------------------------------------------------------
    s7 = prs.slides.add_slide(blank)
    add_header(s7, "5 • Analysis (Chart 1 of 4)", "TCAM / Flow-Table Growth Under Spoofed SYN Flood", 7)

    add_picture_fit(s7, os.path.join(CHARTS_DIR, "fig1_tcam_spoofed.png"),
                    Inches(0.65), Inches(1.35), Inches(8.15), Inches(5.45))

    metrics_s7 = [
        ("99.48%", "Lower Mean Flows vs. SF-DaM\n(80.02 vs. 15,404.07 on s4)", TEAL, TEAL_BG),
        ("3 Lines", "Steady-State Table Size\n(2 rules + header vs. 28,925 peak)", TEAL, TEAL_BG),
        ("41.82%", "Lower Mean HTTP Latency\n(92.93 ms vs. 159.73 ms SF-DaM)", NAVY_LIGHT, CARD_BG),
    ]
    for i, (big, sub, col, bgc) in enumerate(metrics_s7):
        top = Inches(1.42 + i * 1.82)
        add_rect(s7, Inches(9.00), top, Inches(3.68), Inches(1.62), bgc, BORDER, 0.75, rounded=True)
        add_textbox(s7, Inches(9.20), top + Inches(0.14), Inches(3.3), Inches(0.55),
                    big, font_size=28, bold=True, color=col)
        add_textbox(s7, Inches(9.20), top + Inches(0.75), Inches(3.3), Inches(0.75),
                    sub, font_size=12.5, color=TEXT_BODY)

    # ---------------------------------------------------------
    # SLIDE 8: 5. Analysis - Chart 2 (CPU & Packet-In)
    # ---------------------------------------------------------
    s8 = prs.slides.add_slide(blank)
    add_header(s8, "5 • Analysis (Chart 2 of 4)", "Control-Plane CPU Utilization & Packet-In Rate", 8)

    add_picture_fit(s8, os.path.join(CHARTS_DIR, "fig2_cpu_packetin.png"),
                    Inches(0.65), Inches(1.25), Inches(12.03), Inches(4.55))

    add_rect(s8, Inches(0.65), Inches(5.92), Inches(12.03), Inches(1.02), CARD_BG, BORDER, 0.75, rounded=True)
    tb8 = add_textbox(s8, Inches(0.85), Inches(5.98), Inches(11.65), Inches(0.90))
    add_bullets(tb8.text_frame, [
        ("CPU Savings:", "Spoofed mean CPU drops 99.86% vs. No Defense (0.08% vs. 61.21%); Botnet mean CPU drops 98.87% (1.02% vs. 90.34%)."),
        ("Telemetry Note:", "controller_sfdam.csv (321 rows) cleanly captures SF-DaM's 741 Packet-In/s flash-crowd spike; controller_adaptsyn.csv had multi-run interleaving (disclosed in Sec. V-E)."),
    ], font_size=12, space_after=4)

    # ---------------------------------------------------------
    # SLIDE 9: 5. Analysis - Chart 3 (Legit Survival & Botnet Latency)
    # ---------------------------------------------------------
    s9 = prs.slides.add_slide(blank)
    add_header(s9, "5 • Analysis (Chart 3 of 4)", "Legitimate HTTP 200 Survival & Botnet Attack Latency", 9)

    add_picture_fit(s9, os.path.join(CHARTS_DIR, "fig3_legit_survival.png"),
                    Inches(0.65), Inches(1.25), Inches(12.03), Inches(4.55))

    add_rect(s9, Inches(0.65), Inches(5.92), Inches(12.03), Inches(1.02), CARD_BG, BORDER, 0.75, rounded=True)
    tb9 = add_textbox(s9, Inches(0.85), Inches(5.98), Inches(11.65), Inches(0.90))
    add_bullets(tb9.text_frame, [
        ("Botnet Survival:", "AdaptSYN-Shield restores 100.0% (60/60) HTTP 200 survival vs. 35.0% (21/60) under No Defense (+65.0 pp) and cuts mean latency by 81.84% (290.94 ms vs. 1,602.06 ms)."),
        ("Design Trade-off:", "Brief 1,408.45 ms peak latency during the 2s micro-probation window keeps borderline bursts observable—avoiding false positives on flash crowds."),
    ], font_size=12, space_after=4)

    # ---------------------------------------------------------
    # SLIDE 10: 5. Analysis - Chart 4 (Flash Crowd Resilience)
    # ---------------------------------------------------------
    s10 = prs.slides.add_slide(blank)
    add_header(s10, "5 • Analysis (Chart 4 of 4)", "Flash Crowd Resilience & False Positive Analysis", 10)

    add_picture_fit(s10, os.path.join(CHARTS_DIR, "fig4_flashcrowd_fpr.png"),
                    Inches(0.65), Inches(1.25), Inches(12.03), Inches(4.55))

    add_rect(s10, Inches(0.65), Inches(5.92), Inches(12.03), Inches(1.02), TEAL_BG, BORDER, 0.75, rounded=True)
    tb10 = add_textbox(s10, Inches(0.85), Inches(5.98), Inches(11.65), Inches(0.90))
    add_bullets(tb10.text_frame, [
        ("Zero False Positives:", "SF-DaM's fixed K=20 blocks all 4 ApacheBench clients (h2–h5) for 60 consecutive seconds (1.7% HTTP 200, 59 timeouts, 1,968.59 ms mean latency)."),
        ("Trust Token Win:", "AdaptSYN-Shield verifies γ >= 0.30, issues 10s Trust Tokens, and delivers 100.0% (60/60) HTTP 200 with 95.33% lower latency (91.93 ms) and 90.02% lower CPU (0.07%)."),
    ], font_size=12, space_after=4)

    # ---------------------------------------------------------
    # SLIDE 11: 5. Analysis - Complete Summary Table
    # ---------------------------------------------------------
    s11 = prs.slides.add_slide(blank)
    add_header(s11, "5 • Analysis (Quantitative Summary)", "Complete Experimental Results (Real CSV Data, n = 60 / run)", 11)

    summary_rows = [
        ["Scenario", "Controller Mode", "Mean Flows (s4)", "Max Flows", "End Flows", "Mean / Max CPU (%)", "HTTP 200 Survival", "Mean / Max Latency (ms)"],
        ["Spoofed", "No Defense", "5,718.02", "6,526", "6,198", "61.21 / 72.70", "100.0% (60/60)", "23.75 / 61.51"],
        ["Spoofed", "SF-DaM Baseline", "15,404.07", "28,925", "28,925", "0.08 / 1.00", "100.0% (60/60)", "159.73 / 694.38"],
        ["Spoofed", "AdaptSYN-Shield", "80.02", "207", "3", "0.08 / 1.00", "100.0% (60/60)", "92.93 / 135.44"],
        ["Botnet", "No Defense", "16,842.92", "25,501", "15,583", "90.34 / 99.20", "35.0% (21/60)", "1,602.06 / 2,019.04"],
        ["Botnet", "SF-DaM Baseline", "81.32", "208", "4", "0.08 / 1.00", "100.0% (60/60)", "138.10 / 262.09"],
        ["Botnet", "AdaptSYN-Shield", "76.25", "208", "4", "1.02 / 11.20", "100.0% (60/60)", "290.94 / 1,408.45"],
        ["Flash Crowd", "No Defense", "51.95", "358", "1", "2.95 / 63.80", "100.0% (60/60)", "10.29 / 47.70"],
        ["Flash Crowd", "SF-DaM Baseline", "41.28", "205", "1", "0.67 / 36.60", "1.7% (1/60)", "1,968.59 / 2,005.45"],
        ["Flash Crowd", "AdaptSYN-Shield", "79.43", "205", "1", "0.07 / 1.00", "100.0% (60/60)", "91.93 / 145.34"],
    ]
    t11_shape = s11.shapes.add_table(len(summary_rows), 8, Inches(0.65), Inches(1.38), Inches(12.03), Inches(5.35))
    t11 = t11_shape.table
    widths_11 = [Inches(1.25), Inches(1.85), Inches(1.45), Inches(1.10), Inches(1.10), Inches(1.65), Inches(1.75), Inches(1.88)]
    for idx, w in enumerate(widths_11):
        t11.columns[idx].width = w

    for r_i, row in enumerate(summary_rows):
        is_adapt = (row[1] == "AdaptSYN-Shield")
        for c_i, val in enumerate(row):
            cell = t11.cell(r_i, c_i)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if r_i == 0:
                cell.fill.fore_color.rgb = NAVY
                col, b = WHITE, True
            elif is_adapt:
                cell.fill.fore_color.rgb = TEAL_BG
                col, b = NAVY, True
            else:
                cell.fill.fore_color.rgb = WHITE if r_i % 2 == 1 else CARD_BG
                col, b = TEXT_BODY, False
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if c_i < 2 else PP_ALIGN.RIGHT
            run = p.add_run()
            run.text = val
            run.font.name = FONT_MAIN
            run.font.size = Pt(11.5)
            run.font.bold = b
            run.font.color.rgb = col

    # ---------------------------------------------------------
    # SLIDE 12: 6. Conclusion, Limitations & Q&A
    # ---------------------------------------------------------
    s12 = prs.slides.add_slide(blank)
    set_bg(s12, NAVY)
    add_rect(s12, Inches(0), Inches(0), Inches(0.22), SLIDE_H, TEAL)
    add_textbox(s12, Inches(0.85), Inches(0.55), Inches(10.0), Inches(0.32),
                "6 • CONCLUSION & FUTURE WORK", font_size=11, bold=True, color=TEAL)
    add_textbox(s12, Inches(0.85), Inches(0.88), Inches(11.5), Inches(0.60),
                "Key Takeaways, Limitations & Future Directions", font_size=26, bold=True, color=WHITE)

    add_rect(s12, Inches(0.85), Inches(1.75), Inches(5.65), Inches(4.15), NAVY_LIGHT, BORDER, 0.5, rounded=True)
    add_textbox(s12, Inches(1.10), Inches(1.92), Inches(5.1), Inches(0.40),
                "Transparent Limitations & Future Work", font_size=16, bold=True, color=TEAL)
    tb_lim = add_textbox(s12, Inches(1.10), Inches(2.40), Inches(5.15), Inches(3.35))
    add_bullets(tb_lim.text_frame, [
        ("OpenFlow 1.0 Constraint:", "Cannot match TCP flags directly; OF 1.3+ / P4 port enables exact SYN-only matching."),
        ("Controller CSV Caveat:", "controller_adaptsyn.csv had multi-run interleaving; all 9 per-scenario CSVs are clean."),
        ("Single-Run OVS:", "60s software OVS runs; multi-seed hardware ASIC trials planned."),
        ("Single Controller:", "Multi-controller & shared access port scaling in future work."),
    ], font_size=12.5, color=TEXT_ON_DARK, space_after=8)

    add_rect(s12, Inches(6.80), Inches(1.75), Inches(5.65), Inches(4.15), NAVY_LIGHT, BORDER, 0.5, rounded=True)
    add_textbox(s12, Inches(7.05), Inches(1.92), Inches(5.1), Inches(0.40),
                "Conclusion & Headline Achievements", font_size=16, bold=True, color=TEAL)
    tb_win = add_textbox(s12, Inches(7.05), Inches(2.40), Inches(5.15), Inches(3.35))
    add_bullets(tb_win.text_frame, [
        ("O(1) Spoof Shield:", "99.48% fewer mean flows & 3 steady-state lines vs. 28,925 SF-DaM peak."),
        ("Zero Switch Polling:", "0 ofp_flow_stats_request calls; 99.86% lower spoofed CPU vs. No Defense."),
        ("100% Survival Everywhere:", "100.0% HTTP 200 across Spoofed, Botnet (vs. 35.0%), and Flash Crowd (vs. 1.7%)."),
    ], font_size=13, color=TEXT_ON_DARK, space_after=12)

    add_textbox(s12, Inches(0.85), Inches(6.25), Inches(11.6), Inches(0.55),
                "Thank You!  Questions & Discussion",
                font_size=22, bold=True, color=WHITE, align=PP_ALIGN.CENTER)

    prs.save(OUT_PPTX)
    print(f"[build_defense_deck] Saved {OUT_PPTX} ({len(prs.slides)} slides)")


if __name__ == "__main__":
    build_deck()
