# region_canvas.py
# Canvas с изображением и редактируемыми областями (draw / move / resize / select).
# Все координаты регионов — нормализованные (0–1) по размеру страницы.
# Canvas НЕ знает про SearchPattern; работает с dict-ами.

import tkinter as tk
from tkinter import simpledialog, Menu
from PIL import Image, ImageTk


class RegionCanvas(tk.Canvas):
    HANDLE_SIZE = 8

    MODE_IDLE = 'idle'
    MODE_DRAW = 'draw'
    MODE_MOVE = 'move'
    MODE_RESIZE = 'resize'

    MIN_ZOOM = 0.25
    MAX_ZOOM = 4.0
    ZOOM_STEP = 1.2

    def __init__(self, parent, **kw):
        kw.setdefault('background', '#444')
        kw.setdefault('highlightthickness', 0)
        kw.setdefault('takefocus', True)
        super().__init__(parent, **kw)

        self._image = None
        self._photo = None
        self._regions = []          # list[dict] — ГЛОБАЛЬНЫЙ список (все страницы)
        self._current_page = 1
        self._active_idx = -1
        self._enabled = False       # можно ли редактировать
        self._mode = self.MODE_IDLE
        self._drag_start = None
        self._drag_origin_region = None
        self._drag_handle = None
        self._new_rect_id = None
        self._highlight = None      # (bbox_norm, label, color) или None

        # Callbacks (опциональные)
        self.on_region_added = None
        self.on_region_changed = None
        self.on_region_deleted = None
        self.on_region_selected = None

        self.bind('<ButtonPress-1>', self._on_press)
        self.bind('<B1-Motion>', self._on_drag)
        self.bind('<ButtonRelease-1>', self._on_release)
        self.bind('<Double-Button-1>', self._on_double_click)
        self.bind('<Button-3>', self._on_right_click)
        self.bind('<Delete>', self._on_delete_key)
        self.bind('<MouseWheel>', self._on_wheel)
        self.bind('<Button-4>', self._on_wheel_linux)
        self.bind('<Button-5>', self._on_wheel_linux)

        self._zoom = 1.0
        self.on_edit_request = None
        self._resize_job = None
        self._last_width = 0

        self.bind('<Configure>', self._on_configure)
        self._ghost_regions = []
        self._ghost_page = 1

    # ---------- Public API ----------
    def set_image(self, pil_image):
        self._image = pil_image
        self._render_all()

    def set_regions(self, regions, page):
        self._regions = [dict(r) for r in (regions or [])]
        self._current_page = int(page)
        self._active_idx = -1
        self._redraw()

    def set_enabled(self, enabled: bool):
        self._enabled = bool(enabled)
        if not enabled:
            self._mode = self.MODE_IDLE
            self._drag_start = None
            self._clear_new_rect()
        self.configure(cursor='crosshair' if enabled else '')

    def highlight_bbox(self, bbox_norm, label='', color='#ff5252'):
        self._highlight = (tuple(bbox_norm), label, color) if bbox_norm else None
        self._redraw()

    def clear_highlight(self):
        self._highlight = None
        self._redraw()

    def get_selected_idx(self):
        return self._active_idx

    # ───────── Zoom ─────────
    def zoom_in(self):
        self._zoom = min(self.MAX_ZOOM, self._zoom * self.ZOOM_STEP)
        self._render_all()

    def zoom_out(self):
        self._zoom = max(self.MIN_ZOOM, self._zoom / self.ZOOM_STEP)
        self._render_all()

    def reset_zoom(self):
        self._zoom = 1.0
        self._render_all()

    def set_zoom(self, z):
        self._zoom = max(self.MIN_ZOOM, min(self.MAX_ZOOM, float(z)))
        self._render_all()

    def get_zoom(self):
        return self._zoom

    # ───────── Rendering ─────────
    def _render_all(self):
        self.delete('all')
        self._photo = None
        if self._image is None:
            self.create_text(20, 20, text='(нет изображения)',
                             fill='white', anchor='nw')
            return
        cw = max(self.winfo_width(), 400)
        w, h = self._image.size
        base_scale = min(1.0, cw / w) if w else 1.0
        scale = base_scale * self._zoom
        dw, dh = int(w * scale), int(h * scale)
        display = (self._image.resize((dw, dh), Image.LANCZOS)
                   if scale != 1.0 else self._image)
        self._photo = ImageTk.PhotoImage(display)
        self.create_image(0, 0, anchor='nw', image=self._photo)
        self.configure(scrollregion=(0, 0, dw, dh))
        self._last_width = cw
        self._redraw()

    def _on_configure(self, event):
        if event.widget is not self:
            return
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(120, self._on_resize_settled)

    def _on_resize_settled(self):
        self._resize_job = None
        if abs(self._last_width - self.winfo_width()) > 20:
            self._render_all()

    def _redraw(self):
        self.delete('region')
        self.delete('handle')
        self.delete('highlight')
        self.delete('ghost')
        if not self._photo:
            return
        dw = self._photo.width()
        dh = self._photo.height()

        # ─── ghost-области (контекст, не редактируются) ───
        for reg in self._ghost_regions:
            if int(reg.get('page', 1)) != self._current_page:
                continue
            gx0 = reg['x0'] * dw
            gy0 = reg['y0'] * dh
            gx1 = reg['x1'] * dw
            gy1 = reg['y1'] * dh
            self.create_rectangle(gx0, gy0, gx1, gy1,
                                  outline='#8899aa', width=1, dash=(2, 3),
                                  tags='ghost')

        # ─── Регионы на текущей странице ───
        for idx, reg in enumerate(self._regions):
            if int(reg.get('page', 1)) != self._current_page:
                continue
            x0 = reg['x0'] * dw
            y0 = reg['y0'] * dh
            x1 = reg['x1'] * dw
            y1 = reg['y1'] * dh

            is_active = (idx == self._active_idx)
            color = '#00e676' if is_active else '#4caf50'
            width = 3 if is_active else 2
            self.create_rectangle(x0, y0, x1, y1, outline=color, width=width,
                                  tags='region')

            parts = [f"#{idx + 1}"]
            if reg.get('label'):
                parts.append(reg['label'])
            if int(reg.get('weight', 100)) != 100:
                parts.append(f"w={reg['weight']}")
            if reg.get('strict'):
                parts.append("strict")
            text = " ".join(parts)
            self.create_text(x0 + 2, y0 - 8, text=text, anchor='sw',
                             fill=color, font=('Arial', 8, 'bold'),
                             tags='region')

            if is_active:
                self._draw_handles(x0, y0, x1, y1)

        # Highlight найденного фрагмента
        if self._highlight:
            bbox_norm, label, color = self._highlight
            hx0 = bbox_norm[0] * dw
            hy0 = bbox_norm[1] * dh
            hx1 = bbox_norm[2] * dw
            hy1 = bbox_norm[3] * dh
            self.create_rectangle(hx0, hy0, hx1, hy1, outline=color, width=2,
                                  dash=(4, 2), tags='highlight')
            if label:
                self.create_text(hx0, hy1 + 2, text=label, anchor='nw',
                                 fill=color, font=('Arial', 8),
                                 tags='highlight')

    def _draw_handles(self, x0, y0, x1, y1):
        r = self.HANDLE_SIZE // 2
        for name, (cx, cy) in self._handle_points(x0, y0, x1, y1).items():
            self.create_rectangle(cx - r, cy - r, cx + r, cy + r,
                                  fill='white', outline='#4caf50', width=1,
                                  tags=('handle', f'handle_{name}'))

    @staticmethod
    def _handle_points(x0, y0, x1, y1):
        return {
            'nw': (x0, y0), 'n': ((x0 + x1) / 2, y0), 'ne': (x1, y0),
            'w': (x0, (y0 + y1) / 2), 'e': (x1, (y0 + y1) / 2),
            'sw': (x0, y1), 's': ((x0 + x1) / 2, y1), 'se': (x1, y1),
        }

    # ---------- Hit testing ----------
    def _region_at(self, x, y):
        dw, dh = self._photo.width(), self._photo.height()
        for idx in range(len(self._regions) - 1, -1, -1):
            reg = self._regions[idx]
            if int(reg.get('page', 1)) != self._current_page:
                continue
            rx0, ry0 = reg['x0'] * dw, reg['y0'] * dh
            rx1, ry1 = reg['x1'] * dw, reg['y1'] * dh
            if rx0 <= x <= rx1 and ry0 <= y <= ry1:
                return idx
        return -1

    def _handle_at(self, x, y, idx):
        reg = self._regions[idx]
        dw, dh = self._photo.width(), self._photo.height()
        x0, y0 = reg['x0'] * dw, reg['y0'] * dh
        x1, y1 = reg['x1'] * dw, reg['y1'] * dh
        r = self.HANDLE_SIZE
        for name, (cx, cy) in self._handle_points(x0, y0, x1, y1).items():
            if abs(cx - x) <= r and abs(cy - y) <= r:
                return name
        return None

    # ---------- Event handlers ----------
    def _on_press(self, event):
        self.focus_set()
        if not self._photo:
            return
        x = self.canvasx(event.x)
        y = self.canvasy(event.y)

        if not self._enabled:
            # Разрешаем выделить регион даже без редактирования (для подсветки)
            idx = self._region_at(x, y)
            if idx >= 0:
                self._active_idx = idx
                self._redraw()
                if self.on_region_selected:
                    self.on_region_selected(idx)
            return

        # 1) Тянем ручку активного региона?
        if self._active_idx >= 0:
            handle = self._handle_at(x, y, self._active_idx)
            if handle:
                self._mode = self.MODE_RESIZE
                self._drag_handle = handle
                self._drag_start = (x, y)
                self._drag_origin_region = dict(self._regions[self._active_idx])
                return

        # 2) Клик по региону → move
        idx = self._region_at(x, y)
        if idx >= 0:
            self._active_idx = idx
            self._mode = self.MODE_MOVE
            self._drag_start = (x, y)
            self._drag_origin_region = dict(self._regions[idx])
            self._redraw()
            if self.on_region_selected:
                self.on_region_selected(idx)
            return

        # 3) Рисуем новый
        self._active_idx = -1
        self._mode = self.MODE_DRAW
        self._drag_start = (x, y)
        self._clear_new_rect()
        self._new_rect_id = self.create_rectangle(
            x, y, x, y, outline='red', width=2, dash=(4, 2), tags='new')
        self._redraw()

    def _on_drag(self, event):
        if self._mode == self.MODE_IDLE or not self._drag_start:
            return
        x = self.canvasx(event.x)
        y = self.canvasy(event.y)
        x_start, y_start = self._drag_start
        dw = self._photo.width()
        dh = self._photo.height()

        if self._mode == self.MODE_DRAW:
            self.coords(self._new_rect_id, x_start, y_start, x, y)

        elif self._mode == self.MODE_MOVE:
            dx = (x - x_start) / dw
            dy = (y - y_start) / dh
            orig = self._drag_origin_region
            reg = self._regions[self._active_idx]
            reg['x0'] = max(0.0, min(1.0, orig['x0'] + dx))
            reg['y0'] = max(0.0, min(1.0, orig['y0'] + dy))
            reg['x1'] = max(0.0, min(1.0, orig['x1'] + dx))
            reg['y1'] = max(0.0, min(1.0, orig['y1'] + dy))
            self._redraw()

        elif self._mode == self.MODE_RESIZE:
            nx = x / dw
            ny = y / dh
            reg = self._regions[self._active_idx]
            h = self._drag_handle
            if 'w' in h:
                reg['x0'] = max(0.0, min(nx, reg['x1'] - 0.005))
            if 'e' in h:
                reg['x1'] = min(1.0, max(nx, reg['x0'] + 0.005))
            if 'n' in h:
                reg['y0'] = max(0.0, min(ny, reg['y1'] - 0.005))
            if 's' in h:
                reg['y1'] = min(1.0, max(ny, reg['y0'] + 0.005))
            self._redraw()

    def _on_release(self, event):
        if self._mode == self.MODE_DRAW:
            x = self.canvasx(event.x)
            y = self.canvasy(event.y)
            x0, y0 = self._drag_start
            xa, xb = min(x0, x), max(x0, x)
            ya, yb = min(y0, y), max(y0, y)
            self._mode = self.MODE_IDLE
            self._clear_new_rect()
            self._drag_start = None
            if xb - xa < 5 or yb - ya < 5:
                return
            dw = self._photo.width()
            dh = self._photo.height()
            new_reg = {
                'page': self._current_page,
                'x0': max(0.0, xa / dw), 'y0': max(0.0, ya / dh),
                'x1': min(1.0, xb / dw), 'y1': min(1.0, yb / dh),
                'weight': 100, 'strict': False, 'label': '',
            }
            self._regions.append(new_reg)
            self._active_idx = len(self._regions) - 1
            self._redraw()
            if self.on_region_added:
                self.on_region_added(dict(new_reg))

        elif self._mode in (self.MODE_MOVE, self.MODE_RESIZE):
            if self.on_region_changed and self._active_idx >= 0:
                self.on_region_changed(self._active_idx,
                                       dict(self._regions[self._active_idx]))
            self._mode = self.MODE_IDLE
            self._drag_start = None

    def _on_double_click(self, event):
        if not self._photo or not self._enabled:
            return
        x = self.canvasx(event.x)
        y = self.canvasy(event.y)
        idx = self._region_at(x, y)
        if idx < 0:
            return
        label = simpledialog.askstring(
            "Метка области", "Метка (необязательно):",
            initialvalue=self._regions[idx].get('label', ''),
            parent=self.winfo_toplevel())
        if label is not None:
            self._regions[idx]['label'] = label
            self._redraw()
            if self.on_region_changed:
                self.on_region_changed(idx, dict(self._regions[idx]))

    # ───────── Context menu ─────────
    def _on_right_click(self, event):
        if not self._photo:
            return
        x = self.canvasx(event.x)
        y = self.canvasy(event.y)
        idx = self._region_at(x, y)
        if idx < 0:
            return
        self._active_idx = idx
        self._redraw()
        if self.on_region_selected:
            self.on_region_selected(idx)

        menu = Menu(self, tearoff=0)
        menu.add_command(label="✏ Метка...",
                         command=lambda: self._prompt_label(idx))
        menu.add_command(label="⚖ Приоритет...",
                         command=lambda: self._prompt_weight(idx))
        menu.add_command(label="🔒 Strict: вкл/выкл",
                         command=lambda: self._toggle_strict(idx))
        menu.add_separator()
        if not self._enabled:
            menu.add_command(label="✏ Включить редактирование",
                             command=self._enable_editing)
            menu.add_separator()
        menu.add_command(label="🗑 Удалить",
                         command=lambda: self._delete_region(idx))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _on_delete_key(self, event):
        if self._enabled and self._active_idx >= 0:
            self._delete_region(self._active_idx)

    # ---------- Region mutations ----------
    def _prompt_label(self, idx):
        label = simpledialog.askstring(
            "Метка области", "Метка:",
            initialvalue=self._regions[idx].get('label', ''),
            parent=self.winfo_toplevel())
        if label is not None:
            self._regions[idx]['label'] = label
            self._redraw()
            if self.on_region_changed:
                self.on_region_changed(idx, dict(self._regions[idx]))

    def _prompt_weight(self, idx):
        w = simpledialog.askinteger(
            "Приоритет", "Вес (1–1000, больше = проверяется первым):",
            initialvalue=int(self._regions[idx].get('weight', 100)),
            minvalue=1, maxvalue=1000,
            parent=self.winfo_toplevel())
        if w is not None:
            self._regions[idx]['weight'] = w
            self._redraw()
            if self.on_region_changed:
                self.on_region_changed(idx, dict(self._regions[idx]))

    def _toggle_strict(self, idx):
        self._regions[idx]['strict'] = not self._regions[idx].get('strict', False)
        self._redraw()
        if self.on_region_changed:
            self.on_region_changed(idx, dict(self._regions[idx]))

    def _delete_region(self, idx):
        if 0 <= idx < len(self._regions):
            del self._regions[idx]
            self._active_idx = -1
            self._redraw()
            if self.on_region_deleted:
                self.on_region_deleted(idx)

    # ---------- Utils ----------
    def _clear_new_rect(self):
        if self._new_rect_id:
            self.delete(self._new_rect_id)
            self._new_rect_id = None

    def _enable_editing(self):
        if self.on_edit_request:
            self.on_edit_request()

    # ───────── Wheel: ctrl = zoom, shift = h-scroll, обычно = v-scroll ─────────
    def _on_wheel(self, event):
        if event.state & 0x4:  # Ctrl
            if event.delta > 0:
                self.zoom_in()
            else:
                self.zoom_out()
            return
        if event.state & 0x1:  # Shift
            self.xview_scroll(int(-1 * (event.delta / 120)), 'units')
            return
        self.yview_scroll(int(-1 * (event.delta / 120)), 'units')

    def _on_wheel_linux(self, event):
        if event.state & 0x4:  # Ctrl
            if event.num == 4:
                self.zoom_in()
            elif event.num == 5:
                self.zoom_out()
            return
        if event.num == 4:
            self.yview_scroll(-1, 'units')
        elif event.num == 5:
            self.yview_scroll(1, 'units')

    def set_ghost_regions(self, regions, page):
        self._ghost_regions = [dict(r) for r in (regions or [])]
        self._ghost_page = int(page)
        self._redraw()