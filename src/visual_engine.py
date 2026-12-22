"""Manim CE 9:16 (1080x1920) animated scene engine for faceless explainer Shorts.

Uses Pango/Text (no LaTeX required) so renders are fast and reliable on GitHub Actions.
Reads story + exact per-scene durations from env vars `STORY_JSON_PATH` and `TIMINGS_JSON_PATH`.
"""

from __future__ import annotations

import json
import math
import os
import random
from pathlib import Path
from typing import Any

import numpy as np
from manim import (
    DOWN,
    LEFT,
    ORIGIN,
    RIGHT,
    UL,
    UP,
    Arc,
    Arrow,
    Circle,
    Create,
    Cross,
    DashedLine,
    Dot,
    Ellipse,
    FadeIn,
    FadeOut,
    GrowFromCenter,
    LaggedStart,
    Line,
    ManimColor,
    MoveAlongPath,
    ParametricFunction,
    Polygon,
    Rectangle,
    RoundedRectangle,
    Scene,
    SurroundingRectangle,
    Text,
    VGroup,
    ValueTracker,
    Write,
    always_redraw,
    config,
    linear,
    rate_functions,
    there_and_back,
)

# Vertical 9:16 Shorts configuration
config.pixel_width = 1080
config.pixel_height = 1920
config.frame_width = 9.0
config.frame_height = 16.0
config.frame_rate = 30
config.background_color = "#060913"

FONT_MAIN = "DejaVu Sans"


def _hex(theme: dict[str, str], token: str, fallback: str = "#00E5FF") -> str:
    if token.startswith("#"):
        return token
    return theme.get(token, fallback)


def _glow_circle(radius: float, color: str, fill_opacity: float = 0.25) -> VGroup:
    layers = VGroup()
    for mult, op in ((1.65, 0.08), (1.32, 0.14), (1.12, 0.22)):
        layers.add(
            Circle(
                radius=radius * mult,
                stroke_width=0,
                fill_color=color,
                fill_opacity=op,
            )
        )
    core = Circle(
        radius=radius,
        stroke_color=color,
        stroke_width=4,
        fill_color=color,
        fill_opacity=fill_opacity,
    )
    layers.add(core)
    return layers


def _safe_text(
    content: str,
    font_size: int = 36,
    color: str = "#FFFFFF",
    weight: str = "BOLD",
    max_width: float = 7.4,
    line_spacing: float = 1.08,
) -> VGroup | Text:
    text_str = str(content)
    if "\n" in text_str:
        lines = [ln for ln in text_str.split("\n")]
        mobs = [
            Text(
                ln if ln.strip() else " ",
                font=FONT_MAIN,
                font_size=font_size,
                color=color,
                weight=weight,
            )
            for ln in lines
        ]
        grp = VGroup(*mobs).arrange(DOWN, buff=max(0.12, font_size * 0.006 * line_spacing), aligned_edge=ORIGIN)
        if grp.width > max_width:
            grp.scale_to_fit_width(max_width)
        return grp
    txt = Text(
        text_str,
        font=FONT_MAIN,
        font_size=font_size,
        color=color,
        weight=weight,
        line_spacing=line_spacing,
    )
    if txt.width > max_width:
        txt.scale_to_fit_width(max_width)
    return txt


class AnimatedShortScene(Scene):
    def construct(self) -> None:
        story_path = Path(os.environ["STORY_JSON_PATH"])
        timings_path = Path(os.environ["TIMINGS_JSON_PATH"])
        story: dict[str, Any] = json.loads(story_path.read_text(encoding="utf-8"))
        timings: list[dict[str, Any]] = json.loads(timings_path.read_text(encoding="utf-8"))

        self.theme = story.get(
            "theme",
            {
                "bg": "#060913",
                "primary": "#FFB300",
                "secondary": "#00E5FF",
                "accent": "#A855F7",
                "danger": "#FB7185",
                "success": "#10B981",
            },
        )
        self.camera.background_color = ManimColor(self.theme.get("bg", "#060913"))

        # Subtle background blueprint grid + drifting stars
        bg_layer = self._build_background()
        self.add(bg_layer)

        total_scenes = len(story["scenes"])
        total_duration = sum(float(t["duration"]) for t in timings)
        progress_tracker = ValueTracker(0.0)
        progress_bar_bg = Line(
            start=np.array([-3.9, 7.35, 0]),
            end=np.array([3.9, 7.35, 0]),
            color="#1E293B",
            stroke_width=8,
        )
        accent_hex = _hex(self.theme, "primary", "#FFB300")
        progress_bar_fg = always_redraw(
            lambda: Line(
                start=np.array([-3.9, 7.35, 0]),
                end=np.array([-3.9 + 7.8 * max(0.002, min(1.0, progress_tracker.get_value())), 7.35, 0]),
                color=accent_hex,
                stroke_width=8,
            )
        )
        self.add(progress_bar_bg, progress_bar_fg)

        # Render each scene strictly locked to its voiceover duration
        elapsed_total = 0.0
        for idx, (scene_data, timing) in enumerate(zip(story["scenes"], timings)):
            dur = float(timing["duration"])
            stype = scene_data.get("type", "energy_core")
            scene_color = _hex(self.theme, scene_data.get("color", "primary"))

            target_prog_end = (elapsed_total + dur) / max(total_duration, 0.1)
            self._scene_spent = 0.0
            self._scene_dur = dur

            group = VGroup()
            if stype == "hero_title":
                group = self._render_hero_title(scene_data, scene_color, dur)
            elif stype == "flow_diagram":
                group = self._render_flow_diagram(scene_data, scene_color, dur)
            elif stype == "compare_bars":
                group = self._render_compare_bars(scene_data, scene_color, dur)
            elif stype == "energy_core":
                group = self._render_energy_core(scene_data, scene_color, dur)
            elif stype == "wave_field":
                group = self._render_wave_field(scene_data, scene_color, dur)
            elif stype == "orbit_system":
                group = self._render_orbit_system(scene_data, scene_color, dur)
            elif stype == "stat_spotlight":
                group = self._render_stat_spotlight(scene_data, scene_color, dur)
            elif stype == "timeline_steps":
                group = self._render_timeline_steps(scene_data, scene_color, dur)
            elif stype == "landmark_tower":
                group = self._render_landmark_tower(scene_data, scene_color, dur)
            elif stype == "fact_cards":
                group = self._render_fact_cards(scene_data, scene_color, dur)
            elif stype == "split_myth":
                group = self._render_split_myth(scene_data, scene_color, dur)
            elif stype == "map_pin":
                group = self._render_map_pin(scene_data, scene_color, dur)
            elif stype == "takeaway_card":
                group = self._render_takeaway_card(scene_data, scene_color, dur)
            else:
                group = self._render_energy_core(scene_data, scene_color, dur)

            progress_tracker.set_value(target_prog_end)

            # Hold the scene visual on screen until right before the cut, then transition out
            if idx < total_scenes - 1:
                out_t = 0.28
                hold_t = self._remaining() - out_t
                if hold_t > 0.02:
                    self.wait(hold_t)
                    self._scene_spent += hold_t
                self._play(FadeOut(group, shift=UP * 0.25), run_time=min(out_t, max(0.08, self._remaining())))
            else:
                rem = self._remaining()
                if rem > 0.02:
                    self.wait(rem)
                    self._scene_spent += rem

            elapsed_total += dur

    # ---------- Timing helpers ----------
    def _remaining(self) -> float:
        return max(0.0, self._scene_dur - self._scene_spent)

    def _play(self, *anims, run_time: float = 0.6, **kwargs) -> None:
        rt = max(0.05, run_time)
        self.play(*anims, run_time=rt, **kwargs)
        self._scene_spent += rt

    def _hold(self, seconds: float) -> None:
        if seconds > 0.02:
            self.wait(seconds)
            self._scene_spent += seconds

    # ---------- Background ----------
    def _build_background(self) -> VGroup:
        bg = VGroup()
        # Subtle grid lines
        for x in np.linspace(-4.0, 4.0, 9):
            bg.add(
                Line(
                    start=np.array([x, -8.0, 0]),
                    end=np.array([x, 8.0, 0]),
                    stroke_color="#11192E",
                    stroke_width=1.2,
                    stroke_opacity=0.55,
                )
            )
        for y in np.linspace(-7.0, 7.0, 15):
            bg.add(
                Line(
                    start=np.array([-4.5, y, 0]),
                    end=np.array([4.5, y, 0]),
                    stroke_color="#11192E",
                    stroke_width=1.2,
                    stroke_opacity=0.55,
                )
            )
        # Soft corner glows
        c1 = Circle(
            radius=4.5,
            stroke_width=0,
            fill_color=_hex(self.theme, "accent", "#A855F7"),
            fill_opacity=0.045,
        ).move_to(np.array([3.2, 5.5, 0]))
        c2 = Circle(
            radius=4.2,
            stroke_width=0,
            fill_color=_hex(self.theme, "secondary", "#00E5FF"),
            fill_opacity=0.04,
        ).move_to(np.array([-3.0, -4.5, 0]))
        bg.add(c1, c2)

        # Crisp ambient stars
        rng = random.Random(1337)
        for _ in range(42):
            sx = rng.uniform(-4.2, 4.2)
            sy = rng.uniform(-7.2, 7.0)
            sr = rng.uniform(0.018, 0.048)
            sop = rng.uniform(0.20, 0.65)
            star = Dot(
                point=np.array([sx, sy, 0]),
                radius=sr,
                color="#CBD5E1",
                fill_opacity=sop,
            )
            bg.add(star)
        return bg

    def _scene_header(self, text: str, color: str) -> VGroup:
        label = _safe_text(text.upper(), font_size=34, color=color, max_width=7.2)
        label.move_to(np.array([0, 5.75, 0]))
        underline = Line(LEFT * 1.4, RIGHT * 1.4, color=color, stroke_width=4).next_to(
            label, DOWN, buff=0.2
        )
        return VGroup(label, underline)

    # ---------- Scene 1: Hero Title ----------
    def _render_hero_title(self, data: dict[str, Any], color: str, dur: float) -> VGroup:
        badge_text = _safe_text(
            data.get("badge", "MIND BLOWN").upper(), font_size=24, color="#060913", max_width=5.4
        )
        badge_bg = RoundedRectangle(
            corner_radius=0.24,
            width=badge_text.width + 0.7,
            height=0.62,
            fill_color=color,
            fill_opacity=1.0,
            stroke_width=0,
        )
        badge = VGroup(badge_bg, badge_text).move_to(np.array([0, 5.25, 0]))

        # Glowing star/sun centerpiece
        sun = _glow_circle(1.25, color, fill_opacity=0.32).move_to(np.array([0, 2.2, 0]))
        rays = VGroup()
        for i in range(12):
            ang = i * (2 * math.pi / 12)
            p1 = sun[-1].get_center() + np.array([math.cos(ang) * 1.55, math.sin(ang) * 1.55, 0])
            p2 = sun[-1].get_center() + np.array([math.cos(ang) * 2.25, math.sin(ang) * 2.25, 0])
            rays.add(Line(p1, p2, color=color, stroke_width=4, stroke_opacity=0.65))

        headline = _safe_text(
            data.get("headline", "THE HIDDEN RULE"),
            font_size=58,
            color="#FFFFFF",
            max_width=7.6,
            line_spacing=1.15,
        ).move_to(np.array([0, -0.55, 0]))

        subline = _safe_text(
            data.get("subline", ""),
            font_size=28,
            color="#CBD5E1",
            weight="NORMAL",
            max_width=7.2,
        ).move_to(np.array([0, -2.15, 0]))

        self._play(
            GrowFromCenter(sun),
            FadeIn(badge, shift=DOWN * 0.2),
            run_time=0.65,
        )
        self._play(
            Create(rays),
            FadeIn(headline, shift=UP * 0.35),
            run_time=0.75,
        )
        self._play(FadeIn(subline, shift=UP * 0.2), run_time=0.45)

        # Gentle pulsing energy while voice finishes
        rem = self._remaining() - 0.32
        while rem > 1.0:
            step = min(1.3, rem)
            self._play(
                sun.animate.scale(1.12),
                rays.animate.rotate(math.pi / 12),
                run_time=step * 0.5,
                rate_func=there_and_back,
            )
            rem = self._remaining() - 0.32
        return VGroup(badge, sun, rays, headline, subline)

    # ---------- Scene 2: Flow / Collision Diagram ----------
    def _render_flow_diagram(self, data: dict[str, Any], color: str, dur: float) -> VGroup:
        header = self._scene_header(data.get("title", "HOW IT WORKS"), color)
        nodes = data.get("nodes", ["INPUT", "PROCESS", "OUTPUT"])
        sublabels = data.get("node_labels", ["", "", ""])
        mode = data.get("flow_mode", "forward")

        positions = [np.array([-2.6, 1.55, 0]), np.array([0, 1.55, 0]), np.array([2.6, 1.55, 0])]
        node_groups = VGroup()
        boxes = []

        if mode == "bounce":
            # Draw ONLY the glowing barrier wall in the center (no static boxes behind moving protons)
            wall_pos = positions[1]
            wall = RoundedRectangle(
                corner_radius=0.14,
                width=0.46,
                height=3.8,
                fill_color=color,
                fill_opacity=0.35,
                stroke_color=color,
                stroke_width=4,
            ).move_to(wall_pos)
            glow = RoundedRectangle(
                corner_radius=0.24,
                width=1.05,
                height=4.2,
                fill_color=color,
                fill_opacity=0.14,
                stroke_width=0,
            ).move_to(wall_pos)
            lbl = _safe_text(nodes[1], font_size=28, color=color, max_width=2.8).next_to(wall, UP, buff=0.35)
            sub = _safe_text(sublabels[1], font_size=22, color="#94A3B8", weight="NORMAL", max_width=3.0).next_to(wall, DOWN, buff=0.32)
            node_groups.add(VGroup(glow, wall, lbl, sub))
        else:
            for i in range(3):
                c = color if i == 1 else _hex(self.theme, "secondary", "#00E5FF")
                box = RoundedRectangle(
                    corner_radius=0.28,
                    width=2.05,
                    height=1.55,
                    fill_color="#0F172A",
                    fill_opacity=0.95,
                    stroke_color=c,
                    stroke_width=4,
                ).move_to(positions[i])
                lbl = _safe_text(nodes[i], font_size=24, color="#FFFFFF", max_width=1.8).move_to(box.get_center())
                sub = _safe_text(sublabels[i], font_size=20, color="#94A3B8", weight="NORMAL", max_width=2.2).next_to(box, DOWN, buff=0.28)
                g = VGroup(box, lbl, sub)
                boxes.append(box)
                node_groups.add(g)

        self._play(FadeIn(header, shift=DOWN * 0.2), run_time=0.45)
        self._play(LaggedStart(*[GrowFromCenter(n) for n in node_groups], lag_ratio=0.18), run_time=0.75)

        extra = VGroup()
        if mode == "bounce":
            # Two glowing protons rush inward, repel off barrier, bounce back repeatedly!
            p_left = VGroup(
                _glow_circle(0.56, "#FFB300", fill_opacity=0.95),
                _safe_text("+", font_size=46, color="#060913", max_width=0.5),
            ).move_to(np.array([-2.9, 1.55, 0]))
            p_right = VGroup(
                _glow_circle(0.56, "#FFB300", fill_opacity=0.95),
                _safe_text("+", font_size=46, color="#060913", max_width=0.5),
            ).move_to(np.array([2.9, 1.55, 0]))
            lbl_l = _safe_text(nodes[0], font_size=22, color="#FFB300", max_width=2.1).move_to(np.array([-2.6, 0.25, 0]))
            lbl_r = _safe_text(nodes[2], font_size=22, color="#FFB300", max_width=2.1).move_to(np.array([2.6, 0.25, 0]))
            extra.add(p_left, p_right, lbl_l, lbl_r)

            note = _safe_text("LIKE CHARGES REPEL", font_size=30, color=color, max_width=6.6).move_to(np.array([0, -1.55, 0]))
            extra.add(note)
            self._play(
                FadeIn(p_left), FadeIn(p_right), FadeIn(lbl_l), FadeIn(lbl_r),
                FadeIn(note, shift=UP * 0.15),
                run_time=0.45,
            )

            rem = self._remaining() - 0.32
            while rem > 1.2:
                self._play(
                    p_left.animate.move_to(np.array([-0.85, 1.55, 0])),
                    p_right.animate.move_to(np.array([0.85, 1.55, 0])),
                    run_time=0.55,
                    rate_func=rate_functions.ease_in_cubic,
                )
                spark = _glow_circle(0.35, color, fill_opacity=0.45).move_to(np.array([0, 1.55, 0]))
                self._play(
                    GrowFromCenter(spark),
                    p_left.animate.move_to(np.array([-2.9, 1.55, 0])),
                    p_right.animate.move_to(np.array([2.9, 1.55, 0])),
                    run_time=0.6,
                    rate_func=rate_functions.ease_out_cubic,
                )
                self._play(FadeOut(spark), run_time=0.18)
                rem = self._remaining() - 0.32
        else:
            a1 = Arrow(positions[0] + RIGHT * 1.1, positions[1] + LEFT * 1.1, color=color, buff=0.05, stroke_width=5)
            a2 = Arrow(positions[1] + RIGHT * 1.1, positions[2] + LEFT * 1.1, color=color, buff=0.05, stroke_width=5)
            extra.add(a1, a2)
            self._play(Create(a1), Create(a2), run_time=0.55)
            rem = self._remaining() - 0.32
            while rem > 1.1:
                pkt = _glow_circle(0.18, _hex(self.theme, "primary", "#FFB300"), fill_opacity=0.95).move_to(positions[0])
                self._play(MoveAlongPath(pkt, Line(positions[0], positions[2])), run_time=0.95)
                self._play(FadeOut(pkt), run_time=0.12)
                rem = self._remaining() - 0.32

        return VGroup(header, node_groups, extra)

    # ---------- Scene 3: Compare Bars ----------
    def _render_compare_bars(self, data: dict[str, Any], color: str, dur: float) -> VGroup:
        header = self._scene_header(data.get("title", "COMPARISON"), color)
        bars_data = data.get("bars", [])
        self._play(FadeIn(header, shift=DOWN * 0.2), run_time=0.45)

        group = VGroup(header)
        base_y = -0.35
        max_h = 4.6
        bar_w = 2.05
        xs = [-1.9, 1.9]

        baseline = Line(LEFT * 3.6 + UP * base_y, RIGHT * 3.6 + UP * base_y, color="#334155", stroke_width=4)
        self._play(Create(baseline), run_time=0.35)
        group.add(baseline)

        for idx, bd in enumerate(bars_data[:2]):
            bc = _hex(self.theme, bd.get("color", "primary"))
            val = max(4.0, min(100.0, float(bd.get("value", 50))))
            bh = max_h * (val / 100.0)
            bar = Rectangle(
                width=bar_w,
                height=bh,
                fill_color=bc,
                fill_opacity=0.88,
                stroke_color="#FFFFFF",
                stroke_width=2.5,
            ).move_to(np.array([xs[idx], base_y + bh / 2.0, 0]))
            disp = _safe_text(bd.get("display", ""), font_size=30, color="#FFFFFF", max_width=2.7).next_to(bar, UP, buff=0.22)
            lbl = _safe_text(bd.get("label", ""), font_size=24, color="#CBD5E1", max_width=2.6).next_to(
                np.array([xs[idx], base_y, 0]), DOWN, buff=0.28
            )
            self._play(FadeIn(bar, shift=UP * 0.35), Write(disp), FadeIn(lbl), run_time=0.75)
            group.add(bar, disp, lbl)

        callout_txt = data.get("callout", "")
        if callout_txt:
            ct = _safe_text(callout_txt.upper(), font_size=38, color="#060913", max_width=6.4)
            cbg = RoundedRectangle(
                corner_radius=0.22,
                width=ct.width + 0.85,
                height=0.92,
                fill_color=color,
                fill_opacity=1.0,
                stroke_width=0,
            )
            callout = VGroup(cbg, ct).move_to(np.array([0, -2.05, 0]))
            self._play(GrowFromCenter(callout), run_time=0.55)
            group.add(callout)

        rem = self._remaining() - 0.32
        if rem > 0.6 and callout_txt:
            self._play(callout.animate.scale(1.07), run_time=min(0.8, rem * 0.5), rate_func=there_and_back)
        return group

    # ---------- Scene 4: Energy Core ----------
    def _render_energy_core(self, data: dict[str, Any], color: str, dur: float) -> VGroup:
        header = self._scene_header(data.get("title", "KEY CONCEPT"), color)
        n_rings = int(data.get("rings", 4))
        center = np.array([0, 1.35, 0])

        core = _glow_circle(1.25, color, fill_opacity=0.28).move_to(center)
        core_lbl = _safe_text(data.get("core_label", "CORE"), font_size=40, color="#FFFFFF", max_width=3.6).move_to(center)

        rings = VGroup()
        for i in range(n_rings):
            r = 1.85 + i * 0.48
            arc = Arc(
                radius=r,
                start_angle=i * 0.8,
                angle=math.pi * 1.45,
                stroke_color=color,
                stroke_width=4,
                stroke_opacity=max(0.25, 0.85 - i * 0.16),
            ).move_to(center)
            rings.add(arc)

        self._play(FadeIn(header, shift=DOWN * 0.2), GrowFromCenter(core), run_time=0.65)
        self._play(LaggedStart(*[Create(r) for r in rings], lag_ratio=0.12), Write(core_lbl), run_time=0.85)

        rem = self._remaining() - 0.32
        while rem > 0.8:
            step = min(1.5, rem)
            self._play(
                rings.animate.rotate(math.pi / 2),
                core.animate.scale(1.09),
                run_time=step,
                rate_func=linear,
            )
            rem = self._remaining() - 0.32

        return VGroup(header, core, rings, core_lbl)

    # ---------- Scene 5: Wave Field (Quantum Tunneling Visual!) ----------
    def _render_wave_field(self, data: dict[str, Any], color: str, dur: float) -> VGroup:
        header = self._scene_header(data.get("title", "WAVE MECHANICS"), color)
        phase = ValueTracker(0.0)
        y_mid = 1.45

        barrier_color = _hex(self.theme, "accent", "#A855F7")
        barrier = Rectangle(
            width=1.05,
            height=4.0,
            fill_color=barrier_color,
            fill_opacity=0.28,
            stroke_color=barrier_color,
            stroke_width=4,
        ).move_to(np.array([0.0, y_mid, 0]))
        b_lbl = _safe_text(data.get("barrier_label", "BARRIER"), font_size=24, color=barrier_color, max_width=2.5).next_to(barrier, UP, buff=0.22)

        def wave_func(x: float) -> np.ndarray:
            p = phase.get_value()
            if x < -0.52:
                amp = 1.15
            elif x <= 0.52:
                # Exponential decay right through the wall!
                frac = (x + 0.52) / 1.04
                amp = 1.15 * math.exp(-2.05 * frac)
            else:
                amp = 1.15 * math.exp(-2.05) * 1.65
            return np.array([x, y_mid + amp * math.sin(4.2 * x - p), 0])

        wave_mob = always_redraw(
            lambda: ParametricFunction(
                wave_func,
                t_range=[-3.9, 3.9, 0.05],
                stroke_color=color,
                stroke_width=6,
            )
        )
        axis = DashedLine(LEFT * 3.9 + UP * y_mid, RIGHT * 3.9 + UP * y_mid, color="#334155", stroke_width=2)

        left_lbl = _safe_text(data.get("left_label", "Incoming Wave"), font_size=22, color="#CBD5E1", weight="NORMAL", max_width=3.2).move_to(np.array([-2.2, -1.05, 0]))
        right_lbl = _safe_text(data.get("right_label", "Leaks Through!"), font_size=24, color=_hex(self.theme, "success", "#10B981"), max_width=3.0).move_to(np.array([2.25, -1.05, 0]))

        self._play(FadeIn(header, shift=DOWN * 0.2), Create(axis), FadeIn(barrier), Write(b_lbl), run_time=0.7)
        self.add(wave_mob)
        self._play(FadeIn(left_lbl), FadeIn(right_lbl), run_time=0.45)

        rem = self._remaining() - 0.32
        if rem > 0.2:
            self._play(phase.animate.set_value(rem * 5.2), run_time=rem, rate_func=linear)

        self.remove(wave_mob)
        return VGroup(header, axis, barrier, b_lbl, left_lbl, right_lbl)

    # ---------- Scene 6: Orbit System ----------
    def _render_orbit_system(self, data: dict[str, Any], color: str, dur: float) -> VGroup:
        header = self._scene_header(data.get("title", "ORBITAL SYSTEM"), color)
        center = np.array([0, 1.55, 0])

        nucleus = _glow_circle(0.75, _hex(self.theme, "primary", "#FFB300"), fill_opacity=0.85).move_to(center)
        n_lbl = _safe_text(data.get("center_label", "He"), font_size=40, color="#060913", max_width=1.2).move_to(center)

        orbit1 = Circle(radius=1.75, stroke_color=color, stroke_width=2.5, stroke_opacity=0.65).move_to(center)
        orbit2 = Circle(radius=2.65, stroke_color=_hex(self.theme, "secondary", "#00E5FF"), stroke_width=2.5, stroke_opacity=0.5).move_to(center)

        e1 = _glow_circle(0.22, color, fill_opacity=0.95).move_to(orbit1.point_at_angle(0))
        e2 = _glow_circle(0.22, _hex(self.theme, "secondary", "#00E5FF"), fill_opacity=0.95).move_to(orbit2.point_at_angle(math.pi))
        caption = _safe_text(data.get("caption", ""), font_size=30, color="#FFFFFF", max_width=7.0).move_to(np.array([0, -1.85, 0]))

        self._play(FadeIn(header, shift=DOWN * 0.2), GrowFromCenter(nucleus), Write(n_lbl), run_time=0.6)
        self._play(Create(orbit1), Create(orbit2), FadeIn(e1), FadeIn(e2), FadeIn(caption, shift=UP * 0.15), run_time=0.65)

        rem = self._remaining() - 0.32
        while rem > 0.7:
            step = min(2.2, rem)
            self._play(
                MoveAlongPath(e1, orbit1),
                MoveAlongPath(e2, orbit2),
                run_time=step,
                rate_func=linear,
            )
            rem = self._remaining() - 0.32

        return VGroup(header, nucleus, n_lbl, orbit1, orbit2, e1, e2, caption)

    # ---------- Scene 7: Stat Spotlight ----------
    def _render_stat_spotlight(self, data: dict[str, Any], color: str, dur: float) -> VGroup:
        header = self._scene_header(data.get("title", "MASSIVE SCALE"), color)
        center = np.array([0, 1.35, 0])
        target_num = int(data.get("number", 100))
        unit = data.get("unit", "")
        subtitle = data.get("subtitle", "")

        bg_ring = Circle(radius=2.35, stroke_color="#1E293B", stroke_width=18).move_to(center)
        val_tracker = ValueTracker(0.0)

        fg_ring = always_redraw(
            lambda: Arc(
                radius=2.35,
                start_angle=math.pi / 2,
                angle=-2 * math.pi * min(1.0, max(0.02, val_tracker.get_value() / max(target_num, 1))),
                stroke_color=color,
                stroke_width=18,
            ).move_to(center)
        )
        num_mob = always_redraw(
            lambda: _safe_text(
                f"{int(round(val_tracker.get_value())):,}",
                font_size=88,
                color="#FFFFFF",
                max_width=3.6,
            ).move_to(center + UP * 0.12)
        )
        unit_mob = _safe_text(unit.upper(), font_size=30, color=color, max_width=6.0).move_to(np.array([0, -1.65, 0]))
        sub_mob = _safe_text(subtitle, font_size=28, color="#CBD5E1", weight="NORMAL", max_width=7.0).move_to(np.array([0, -2.4, 0]))

        self._play(FadeIn(header, shift=DOWN * 0.2), Create(bg_ring), run_time=0.45)
        self.add(fg_ring, num_mob)
        count_rt = min(1.85, max(0.7, self._remaining() * 0.45))
        self._play(
            val_tracker.animate.set_value(target_num),
            FadeIn(unit_mob, shift=UP * 0.15),
            run_time=count_rt,
            rate_func=rate_functions.ease_out_cubic,
        )
        self._play(FadeIn(sub_mob, shift=UP * 0.15), run_time=0.4)

        rem = self._remaining() - 0.32
        if rem > 0.3:
            self._hold(rem)
        self.remove(fg_ring, num_mob)
        return VGroup(header, bg_ring, unit_mob, sub_mob)

    # ---------- Scene 8: Timeline Steps ----------
    def _render_timeline_steps(self, data: dict[str, Any], color: str, dur: float) -> VGroup:
        header = self._scene_header(data.get("title", "HOW IT UNFOLDS"), color)
        steps = data.get("steps", [])[:3]
        self._play(FadeIn(header, shift=DOWN * 0.2), run_time=0.45)

        group = VGroup(header)
        ys = [3.2, 1.15, -0.9]
        line = Line(np.array([-2.7, ys[0], 0]), np.array([-2.7, ys[-1], 0]), color="#334155", stroke_width=5)
        self._play(Create(line), run_time=0.35)
        group.add(line)

        for i, st in enumerate(steps):
            y = ys[i]
            dot = _glow_circle(0.32, color, fill_opacity=0.95).move_to(np.array([-2.7, y, 0]))
            tag = _safe_text(str(st.get("step", f"{i+1}")), font_size=26, color="#060913", max_width=0.5).move_to(np.array([-2.7, y, 0]))
            card = RoundedRectangle(
                corner_radius=0.22,
                width=5.4,
                height=1.25,
                fill_color="#0F172A",
                fill_opacity=0.92,
                stroke_color=color,
                stroke_width=3,
            ).move_to(np.array([0.6, y, 0]))
            lbl = _safe_text(st.get("label", ""), font_size=28, color="#FFFFFF", max_width=4.9).move_to(card.get_center())
            self._play(GrowFromCenter(dot), Write(tag), FadeIn(card, shift=RIGHT * 0.2), Write(lbl), run_time=0.55)
            group.add(dot, tag, card, lbl)

        return group

    # ---------- Scene 9: Illustrated Landmark Tower (Sunset / Sky style!) ----------
    def _render_landmark_tower(self, data: dict[str, Any], color: str, dur: float) -> VGroup:
        header = self._scene_header(data.get("title", "WORLD ICON"), color)
        landmark = str(data.get("landmark", "eiffel")).lower()
        caption = data.get("caption", "")

        # Rounded illustration viewport card with sky gradient bands
        frame_w, frame_h = 7.6, 7.6
        frame_center = np.array([0, 1.35, 0])
        is_sky = landmark == "pisa" or data.get("sky", "sunset") == "sky"
        sky_colors = (
            ["#2563EB", "#3B82F6", "#60A5FA", "#BAE6FD"]
            if is_sky
            else ["#9D174D", "#E11D48", "#FB7185", "#FDBA74"]
        )
        backdrop = VGroup()
        band_h = frame_h / len(sky_colors)
        for i, sc in enumerate(sky_colors):
            y_top = frame_center[1] + frame_h / 2 - i * band_h
            backdrop.add(
                Rectangle(
                    width=frame_w,
                    height=band_h + 0.04,
                    fill_color=sc,
                    fill_opacity=0.95,
                    stroke_width=0,
                ).move_to(np.array([0, y_top - band_h / 2, 0]))
            )
        border = RoundedRectangle(
            corner_radius=0.32,
            width=frame_w,
            height=frame_h,
            stroke_color="#FFFFFF",
            stroke_width=4,
            fill_opacity=0,
        ).move_to(frame_center)

        # Fluffy drifting clouds
        def _cloud(cx: float, cy: float, s: float = 1.0) -> VGroup:
            return VGroup(
                Ellipse(width=1.4 * s, height=0.55 * s, fill_color="#FFFFFF", fill_opacity=0.9, stroke_width=0),
                Circle(radius=0.34 * s, fill_color="#FFFFFF", fill_opacity=0.9, stroke_width=0).shift(UP * 0.16 * s + LEFT * 0.25 * s),
                Circle(radius=0.28 * s, fill_color="#FFFFFF", fill_opacity=0.9, stroke_width=0).shift(UP * 0.12 * s + RIGHT * 0.22 * s),
            ).move_to(np.array([cx, cy, 0]))

        clouds = VGroup(_cloud(-2.1, 3.85, 0.9), _cloud(2.0, 2.95, 1.05), _cloud(-1.3, 1.95, 0.65))

        # Ground strip + subtle trees
        ground_y = frame_center[1] - frame_h / 2 + 0.72
        ground = Rectangle(
            width=frame_w,
            height=1.45,
            fill_color="#166534" if is_sky else "#3F6212",
            fill_opacity=1.0,
            stroke_width=0,
        ).move_to(np.array([0, ground_y, 0]))
        road = Rectangle(
            width=frame_w,
            height=0.36,
            fill_color="#334155",
            fill_opacity=1.0,
            stroke_width=0,
        ).move_to(np.array([0, frame_center[1] - frame_h / 2 + 0.18, 0]))

        trees = VGroup()
        for tx in (-3.1, -2.55, 2.55, 3.1):
            trees.add(
                Circle(radius=0.42, fill_color="#14532D", fill_opacity=0.95, stroke_width=0).move_to(
                    np.array([tx, ground_y + 0.85, 0])
                ),
                Rectangle(width=0.14, height=0.45, fill_color="#78350F", fill_opacity=1.0, stroke_width=0).move_to(
                    np.array([tx, ground_y + 0.45, 0])
                ),
            )

        # Build stylized landmark silhouette
        base_y = ground_y + 0.68
        tower = VGroup()
        if landmark == "pisa":
            body = VGroup()
            for tier in range(5):
                tw = 1.95 - tier * 0.06
                th = 0.78
                rect = RoundedRectangle(
                    corner_radius=0.06,
                    width=tw,
                    height=th,
                    fill_color="#F8FAFC",
                    fill_opacity=1.0,
                    stroke_color="#475569",
                    stroke_width=2.5,
                ).move_to(np.array([0, base_y + 0.39 + tier * 0.8, 0]))
                body.add(rect)
                for ax in np.linspace(-tw / 2 + 0.25, tw / 2 - 0.25, 4):
                    body.add(
                        RoundedRectangle(
                            corner_radius=0.08,
                            width=0.18,
                            height=0.44,
                            fill_color="#CBD5E1",
                            fill_opacity=0.95,
                            stroke_color="#64748B",
                            stroke_width=1.5,
                        ).move_to(np.array([ax, rect.get_center()[1], 0]))
                    )
            top = RoundedRectangle(
                corner_radius=0.06, width=1.35, height=0.62,
                fill_color="#F8FAFC", fill_opacity=1.0, stroke_color="#475569", stroke_width=2.5
            ).move_to(np.array([0, base_y + 4.35, 0]))
            pole = Line(top.get_top(), top.get_top() + UP * 0.72, color="#1E293B", stroke_width=4)
            flag = Polygon(
                pole.get_end(),
                pole.get_end() + RIGHT * 0.55 + DOWN * 0.08,
                pole.get_end() + RIGHT * 0.55 + DOWN * 0.36,
                pole.get_end() + DOWN * 0.28,
                fill_color="#16A34A", fill_opacity=1.0, stroke_color="#FFFFFF", stroke_width=1.5,
            )
            body.add(top, pole, flag)
            body.rotate(-0.11, about_point=np.array([0, base_y, 0]))
            tower.add(body)
        elif landmark == "pyramid":
            p_main = Polygon(
                np.array([-2.3, base_y, 0]),
                np.array([2.3, base_y, 0]),
                np.array([0, base_y + 4.2, 0]),
                fill_color="#D97706", fill_opacity=0.98, stroke_color="#78350F", stroke_width=3,
            )
            p_shade = Polygon(
                np.array([0, base_y, 0]),
                np.array([2.3, base_y, 0]),
                np.array([0, base_y + 4.2, 0]),
                fill_color="#92400E", fill_opacity=0.45, stroke_width=0,
            )
            tower.add(p_main, p_shade)
        elif landmark == "rocket":
            body = RoundedRectangle(corner_radius=0.35, width=1.15, height=3.4, fill_color="#F8FAFC", fill_opacity=1.0, stroke_color="#334155", stroke_width=3).move_to(np.array([0, base_y + 2.35, 0]))
            nose = Polygon(np.array([-0.58, base_y + 3.9, 0]), np.array([0.58, base_y + 3.9, 0]), np.array([0, base_y + 5.15, 0]), fill_color="#EF4444", fill_opacity=1.0, stroke_color="#7F1D1D", stroke_width=2.5)
            window = Circle(radius=0.25, fill_color="#38BDF8", fill_opacity=0.95, stroke_color="#0F172A", stroke_width=3).move_to(np.array([0, base_y + 3.0, 0]))
            flame = Polygon(np.array([-0.38, base_y + 0.65, 0]), np.array([0.38, base_y + 0.65, 0]), np.array([0, base_y - 0.15, 0]), fill_color="#F59E0B", fill_opacity=0.95, stroke_width=0)
            tower.add(flame, body, nose, window)
        else:
            # Classic Eiffel Tower silhouette with arch & cross-decks!
            outer = Polygon(
                np.array([-1.75, base_y, 0]),
                np.array([-0.82, base_y + 1.9, 0]),
                np.array([-0.36, base_y + 3.6, 0]),
                np.array([-0.14, base_y + 5.2, 0]),
                np.array([0.0, base_y + 5.75, 0]),
                np.array([0.14, base_y + 5.2, 0]),
                np.array([0.36, base_y + 3.6, 0]),
                np.array([0.82, base_y + 1.9, 0]),
                np.array([1.75, base_y, 0]),
                fill_color="#312E48",
                fill_opacity=0.98,
                stroke_color="#1E1B2E",
                stroke_width=3.5,
            )
            arch = Arc(radius=0.78, start_angle=0, angle=math.pi, stroke_color="#FDBA74", stroke_width=14).move_to(
                np.array([0, base_y + 0.42, 0])
            )
            deck1 = Rectangle(width=2.1, height=0.22, fill_color="#475569", fill_opacity=1.0, stroke_color="#1E1B2E", stroke_width=2.5).move_to(
                np.array([0, base_y + 1.9, 0])
            )
            deck2 = Rectangle(width=1.08, height=0.18, fill_color="#475569", fill_opacity=1.0, stroke_color="#1E1B2E", stroke_width=2.5).move_to(
                np.array([0, base_y + 3.6, 0])
            )
            lattice = VGroup()
            for ly in np.linspace(base_y + 0.9, base_y + 4.9, 7):
                frac = (ly - base_y) / 5.75
                hw = 1.45 * (1 - frac) + 0.1
                lattice.add(
                    Line(np.array([-hw, ly, 0]), np.array([hw, ly, 0]), color="#94A3B8", stroke_width=2, stroke_opacity=0.65)
                )
            tower.add(outer, arch, lattice, deck1, deck2)

        cap_mob = _safe_text(caption, font_size=28, color="#FFFFFF", max_width=7.0).move_to(np.array([0, -2.95, 0]))

        self._play(FadeIn(header, shift=DOWN * 0.2), FadeIn(backdrop), Create(border), run_time=0.55)
        self._play(FadeIn(ground), FadeIn(road), FadeIn(trees), FadeIn(clouds), run_time=0.5)
        self._play(FadeIn(tower, shift=UP * 0.55), FadeIn(cap_mob, shift=UP * 0.15), run_time=0.85)

        rem = self._remaining() - 0.35
        if rem > 0.8:
            self._play(
                clouds.animate.shift(RIGHT * 0.45),
                tower.animate.scale(1.04, about_point=np.array([0, base_y, 0])),
                run_time=min(3.5, rem),
                rate_func=linear,
            )

        return VGroup(header, backdrop, border, clouds, ground, road, trees, tower, cap_mob)

    # ---------- Scene 10: Fact Cards ----------
    def _render_fact_cards(self, data: dict[str, Any], color: str, dur: float) -> VGroup:
        header = self._scene_header(data.get("title", "KEY FACTS"), color)
        cards = data.get("cards", [])[:3]
        self._play(FadeIn(header, shift=DOWN * 0.2), run_time=0.45)

        group = VGroup(header)
        ys = [3.15, 0.95, -1.25] if len(cards) == 3 else [2.4, -0.35]

        for idx, cd in enumerate(cards):
            y = ys[idx]
            cc = _hex(self.theme, cd.get("color", "primary"))
            box = RoundedRectangle(
                corner_radius=0.26,
                width=7.25,
                height=1.75,
                fill_color="#0F172A",
                fill_opacity=0.94,
                stroke_color=cc,
                stroke_width=3.5,
            ).move_to(np.array([0, y, 0]))
            bar = RoundedRectangle(
                corner_radius=0.1,
                width=0.18,
                height=1.25,
                fill_color=cc,
                fill_opacity=1.0,
                stroke_width=0,
            ).move_to(np.array([-3.25, y, 0]))
            title_mob = _safe_text(cd.get("headline", ""), font_size=30, color=cc, max_width=6.0).move_to(
                np.array([0.12, y + 0.34, 0])
            )
            detail_mob = _safe_text(
                cd.get("detail", ""), font_size=24, color="#E2E8F0", weight="NORMAL", max_width=6.0
            ).move_to(np.array([0.12, y - 0.32, 0]))
            card_grp = VGroup(box, bar, title_mob, detail_mob)
            self._play(FadeIn(card_grp, shift=UP * 0.28), run_time=0.6)
            group.add(card_grp)

        return group

    # ---------- Scene 11: Myth vs Reality Split ----------
    def _render_split_myth(self, data: dict[str, Any], color: str, dur: float) -> VGroup:
        header = self._scene_header(data.get("title", "MYTH VS REALITY"), color)
        myth_txt = data.get("myth", "Common belief")
        reality_txt = data.get("reality", "Actual truth")

        myth_box = RoundedRectangle(
            corner_radius=0.28, width=7.2, height=2.45,
            fill_color="#1F0B14", fill_opacity=0.95, stroke_color="#FB7185", stroke_width=4,
        ).move_to(np.array([0, 2.75, 0]))
        myth_tag = _safe_text("MYTH", font_size=26, color="#FB7185", max_width=3.0).move_to(np.array([0, 3.45, 0]))
        myth_body = _safe_text(myth_txt, font_size=32, color="#FFFFFF", max_width=6.4).move_to(np.array([0, 2.45, 0]))

        real_box = RoundedRectangle(
            corner_radius=0.28, width=7.2, height=2.65,
            fill_color="#071F19", fill_opacity=0.95, stroke_color="#10B981", stroke_width=4.5,
        ).move_to(np.array([0, -0.55, 0]))
        real_tag = _safe_text("REALITY", font_size=26, color="#10B981", max_width=3.0).move_to(np.array([0, 0.22, 0]))
        real_body = _safe_text(reality_txt, font_size=33, color="#FFFFFF", max_width=6.4).move_to(np.array([0, -0.82, 0]))

        self._play(FadeIn(header, shift=DOWN * 0.2), run_time=0.45)
        self._play(FadeIn(myth_box, shift=LEFT * 0.3), FadeIn(myth_tag), Write(myth_body), run_time=0.7)
        cross = Cross(myth_body, stroke_color="#FB7185", stroke_width=5)
        self._play(Create(cross), run_time=0.45)
        self._play(FadeIn(real_box, shift=RIGHT * 0.3), FadeIn(real_tag), Write(real_body), run_time=0.75)

        return VGroup(header, myth_box, myth_tag, myth_body, cross, real_box, real_tag, real_body)

    # ---------- Scene 12: Map Pin Radar ----------
    def _render_map_pin(self, data: dict[str, Any], color: str, dur: float) -> VGroup:
        header = self._scene_header(data.get("title", "LOCATION"), color)
        place = data.get("place", "PARIS, FRANCE")
        coords = data.get("coords", "48.8584° N, 2.2945° E")
        center = np.array([0, 1.55, 0])

        rings = VGroup(
            Circle(radius=2.55, stroke_color=color, stroke_width=2.5, stroke_opacity=0.22).move_to(center),
            Circle(radius=1.85, stroke_color=color, stroke_width=3, stroke_opacity=0.38).move_to(center),
            Circle(radius=1.15, stroke_color=color, stroke_width=3.5, stroke_opacity=0.58).move_to(center),
        )
        pin_head = Circle(radius=0.65, fill_color=color, fill_opacity=0.98, stroke_color="#FFFFFF", stroke_width=4).move_to(center + UP * 0.38)
        pin_dot = Circle(radius=0.22, fill_color="#060913", fill_opacity=1.0, stroke_width=0).move_to(center + UP * 0.38)
        pin_tip = Polygon(
            center + UP * 0.05 + LEFT * 0.44,
            center + UP * 0.05 + RIGHT * 0.44,
            center + DOWN * 0.72,
            fill_color=color, fill_opacity=0.98, stroke_width=0,
        )
        pin = VGroup(pin_tip, pin_head, pin_dot)

        place_mob = _safe_text(place.upper(), font_size=42, color="#FFFFFF", max_width=7.2).move_to(np.array([0, -1.65, 0]))
        coord_mob = _safe_text(coords, font_size=26, color=color, weight="NORMAL", max_width=6.8).move_to(np.array([0, -2.4, 0]))

        self._play(FadeIn(header, shift=DOWN * 0.2), LaggedStart(*[GrowFromCenter(r) for r in rings], lag_ratio=0.14), run_time=0.75)
        self._play(FadeIn(pin, shift=DOWN * 0.4), Write(place_mob), FadeIn(coord_mob), run_time=0.7)

        rem = self._remaining() - 0.35
        while rem > 1.2:
            self._play(
                rings.animate.scale(1.08),
                pin.animate.shift(UP * 0.14),
                run_time=min(1.0, rem * 0.5),
                rate_func=there_and_back,
            )
            rem = self._remaining() - 0.35

        return VGroup(header, rings, pin, place_mob, coord_mob)

    # ---------- Optional Closing Card (kept for backwards compatibility) ----------
    def _render_takeaway_card(self, data: dict[str, Any], color: str, dur: float) -> VGroup:
        card = RoundedRectangle(
            corner_radius=0.42,
            width=7.55,
            height=6.2,
            fill_color="#0B1224",
            fill_opacity=0.92,
            stroke_color=color,
            stroke_width=6,
        ).move_to(np.array([0, 1.5, 0]))
        glow = SurroundingRectangle(card, color=color, buff=0.14, stroke_width=2, stroke_opacity=0.4, corner_radius=0.48)

        kicker = _safe_text(data.get("kicker", "KEY TAKEAWAY").upper(), font_size=28, color=color, max_width=6.0).move_to(np.array([0, 3.65, 0]))
        headline = _safe_text(
            data.get("headline", "STAY CURIOUS"),
            font_size=50,
            color="#FFFFFF",
            max_width=6.6,
            line_spacing=1.22,
        ).move_to(np.array([0, 1.65, 0]))

        cta_txt = _safe_text(data.get("cta", "LIKE & SUBSCRIBE").upper(), font_size=26, color="#060913", max_width=6.2)
        cta_bg = RoundedRectangle(
            corner_radius=0.28,
            width=min(6.7, cta_txt.width + 0.75),
            height=0.88,
            fill_color=color,
            fill_opacity=1.0,
            stroke_width=0,
        )
        cta = VGroup(cta_bg, cta_txt).move_to(np.array([0, -0.55, 0]))

        self._play(FadeIn(card, shift=UP * 0.3), Create(glow), run_time=0.65)
        self._play(FadeIn(kicker), Write(headline), run_time=0.9)
        self._play(GrowFromCenter(cta), run_time=0.55)

        rem = self._remaining()
        while rem > 1.2:
            self._play(cta.animate.scale(1.06), run_time=min(0.95, rem * 0.5), rate_func=there_and_back)
            rem = self._remaining()

        return VGroup(card, glow, kicker, headline, cta)
