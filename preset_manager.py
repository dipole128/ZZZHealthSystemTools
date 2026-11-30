"""
preset_manager.py — управление пресетами outfit{N}.txt.

Этап 1+2: просмотр, редактирование, удаление, дублирование, сохранение.
Preview и очистка INI будут добавлены отдельным этапом.
"""
import os
import re
import copy
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
import preview_system

# ============================================================
# МОДЕЛЬ И ПАРСИНГ
# ============================================================

def _parse_outfit_file(filepath):
    """Парсит outfit{N}.txt в список шагов."""
    steps = []
    current = None
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()
    except Exception:
        return steps

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if re.match(r'^\d+$', stripped):
            if current is not None:
                steps.append(current)
            current = {"index": int(stripped), "vars": []}
        elif stripped.startswith('$') and '=' in stripped and current is not None:
            var, value = stripped.split('=', 1)
            current["vars"].append((var.strip(), value.strip()))
    if current is not None:
        steps.append(current)
    return steps


def load_all_outfits(mod_path):
    """Возвращает список Outfit-словарей."""
    if not mod_path or not os.path.isdir(mod_path):
        return []
    try:
        files = sorted(
            [f for f in os.listdir(mod_path) if re.match(r'^outfit\d+\.txt$', f)],
            key=lambda x: int(re.search(r'outfit(\d+)\.txt', x).group(1))
        )
    except Exception:
        return []

    result = []
    for fname in files:
        num = int(re.search(r'outfit(\d+)\.txt', fname).group(1))
        result.append({
            "number": num,
            "file_name": fname,
            "steps": _parse_outfit_file(os.path.join(mod_path, fname)),
        })
    return result


def save_outfit(outfit, mod_path):
    """Записывает outfit в файл. Индексы шагов перенумеровываются 1..N."""
    if not outfit["steps"]:
        # Если шагов не осталось — удаляем файл
        filepath = os.path.join(mod_path, outfit["file_name"])
        if os.path.exists(filepath):
            try:
                os.remove(filepath)
            except Exception:
                pass
        return

    filepath = os.path.join(mod_path, outfit["file_name"])
    with open(filepath, 'w', encoding='utf-8') as f:
        for i, step in enumerate(outfit["steps"], 1):
            step["index"] = i
            f.write(f"{i}\n")
            for var, value in step["vars"]:
                f.write(f"{var} = {value}\n")
            f.write("\n")


def save_all_outfits(outfits, mod_path):
    for outfit in outfits:
        save_outfit(outfit, mod_path)


# ============================================================
# ОПЕРАЦИИ НАД МОДЕЛЬЮ
# ============================================================

def delete_step(outfit, step_index):
    """Удаляет шаг (0-based index) и перенумеровывает остальные."""
    if 0 <= step_index < len(outfit["steps"]):
        del outfit["steps"][step_index]
        for i, step in enumerate(outfit["steps"], 1):
            step["index"] = i


def duplicate_last_step(outfit):
    """Дублирует последний шаг как новый (с копией значений)."""
    if not outfit["steps"]:
        return
    last = outfit["steps"][-1]
    new_step = {
        "index": len(outfit["steps"]) + 1,
        "vars": copy.deepcopy(last["vars"]),
    }
    outfit["steps"].append(new_step)


def update_step_var(outfit, step_index, var_name, new_value):
    """Меняет значение переменной в шаге. Возвращает True если было найдено."""
    if not (0 <= step_index < len(outfit["steps"])):
        return False
    for i, (var, _) in enumerate(outfit["steps"][step_index]["vars"]):
        if var == var_name:
            outfit["steps"][step_index]["vars"][i] = (var, new_value)
            return True
    return False


# ============================================================
# GUI
# ============================================================

class PresetManagerWindow(tk.Toplevel):
    def __init__(self, parent, mod_path, ini_file_path, log_func, L, on_after_save_cb=None):
        super().__init__(parent)
        self.mod_path = mod_path
        self.ini_file_path = ini_file_path
        self.log_func = log_func
        self.L = L
        self.on_after_save_cb = on_after_save_cb

        self.outfits = load_all_outfits(mod_path)
        self.original_snapshot = copy.deepcopy(self.outfits)
        self.preview_active = False
        self.preview_mode = None  # 'simple' | 'cycle' | None

        # Если preview остался активен после предыдущего запуска (например, после крэша)
        if ini_file_path and preview_system.is_preview_active(ini_file_path):
            self.preview_mode = preview_system.get_preview_mode(ini_file_path)
            self.preview_active = True

        self.title(self._t("preset_window_title", "Preset Manager"))
        self.geometry("900x600")
        self.minsize(700, 450)
        self.transient(parent)

        self._build_ui()
        self._populate_tree()

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _t(self, key, default):
        return self.L.get(key, default)

    # ------------------------------------------------------------
    def _build_ui(self):
        # Шапка
        top = tk.Frame(self)
        top.pack(fill="x", padx=10, pady=(10, 5))

        tk.Label(top, text=self._t("preset_lbl_mod", "Mod: {}").format(self.mod_path),
                 anchor="w", font=("Arial", 9)).pack(fill="x")
        tk.Label(top, text=self._t("preset_lbl_ini", "INI: {}").format(
                     os.path.basename(self.ini_file_path) if self.ini_file_path else "—"),
                 anchor="w", font=("Arial", 9)).pack(fill="x")

        self.lbl_status = tk.Label(top, text="", anchor="w", fg="gray", font=("Arial", 9, "italic"))
        self.lbl_status.pack(fill="x")
        self._update_status()

        # Основная область: слева дерево outfit, справа переменные
        paned = tk.PanedWindow(self, orient="horizontal", sashwidth=5)
        paned.pack(fill="both", expand=True, padx=10, pady=5)

        # Левая часть
        left = tk.Frame(paned)
        paned.add(left, minsize=250, stretch="always")

        tk.Label(left, text=self._t("preset_lbl_outfits", "Outfits & Steps"), anchor="w").pack(fill="x")
        tree_frame = tk.Frame(left)
        tree_frame.pack(fill="both", expand=True)

        self.tree_outfits = ttk.Treeview(tree_frame, show="tree", selectmode="browse")
        sb1 = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree_outfits.yview)
        self.tree_outfits.configure(yscrollcommand=sb1.set)
        sb1.pack(side="right", fill="y")
        self.tree_outfits.pack(side="left", fill="both", expand=True)
        self.tree_outfits.bind("<<TreeviewSelect>>", self._on_tree_select)

        # Правая часть
        right = tk.Frame(paned)
        paned.add(right, minsize=400, stretch="always")

        tk.Label(right, text=self._t("preset_lbl_vars", "Variables in selected step"), anchor="w").pack(fill="x")
        vars_frame = tk.Frame(right)
        vars_frame.pack(fill="both", expand=True)

        self.tree_vars = ttk.Treeview(vars_frame, columns=("var", "value"), show="headings", selectmode="browse")
        self.tree_vars.heading("var", text=self._t("preset_col_var", "Variable"))
        self.tree_vars.heading("value", text=self._t("preset_col_value", "Value"))
        self.tree_vars.column("var", width=250)
        self.tree_vars.column("value", width=150)
        sb2 = ttk.Scrollbar(vars_frame, orient="vertical", command=self.tree_vars.yview)
        self.tree_vars.configure(yscrollcommand=sb2.set)
        sb2.pack(side="right", fill="y")
        self.tree_vars.pack(side="left", fill="both", expand=True)
        self.tree_vars.bind("<Double-1>", self._on_var_double_click)

        # Подсказка по редактированию
        tk.Label(right, text=self._t("preset_hint_edit",
                 "Double-click a value to edit. Changes are saved only by the Save button."),
                 anchor="w", fg="gray", font=("Arial", 8, "italic")).pack(fill="x", pady=(2, 0))

        # Кнопки снизу
        btns = tk.Frame(self)
        btns.pack(fill="x", padx=10, pady=10)

        self.btn_preview = tk.Button(btns, text=self._t("preset_btn_preview", "▶ Preview"),
                                     command=self._on_preview, bg="#fff9c4")
        self.btn_preview.pack(side=tk.LEFT, padx=2)

        self.btn_clear_preview = tk.Button(btns, text=self._t("preset_btn_clear_preview", "⏹ Clear preview"),
                                          command=self._on_clear_preview, bg="#ffe0b2")
        self.btn_clear_preview.pack(side=tk.LEFT, padx=2)

        tk.Frame(btns, width=20).pack(side=tk.LEFT)

        self.btn_add_step = tk.Button(btns, text=self._t("preset_btn_add_step", "+ Step"),
                                      command=self._on_add_step, bg="#e1f5fe")
        self.btn_add_step.pack(side=tk.LEFT, padx=2)

        self.btn_del_step = tk.Button(btns, text=self._t("preset_btn_del_step", "− Step"),
                                      command=self._on_del_step, bg="#ffcdd2")
        self.btn_del_step.pack(side=tk.LEFT, padx=2)

        self.btn_del_outfit = tk.Button(btns, text=self._t("preset_btn_del_outfit", "− Outfit"),
                                        command=self._on_del_outfit, bg="#ffcdd2")
        self.btn_del_outfit.pack(side=tk.LEFT, padx=2)

        # Справа — Сохранить и Закрыть
        tk.Button(btns, text=self._t("preset_btn_close", "Close"),
                  command=self._on_close).pack(side=tk.RIGHT, padx=2)

        self.btn_save = tk.Button(btns, text=self._t("preset_btn_save", "Save changes"),
                                  command=self._on_save, bg="#c8e6c9")
        self.btn_save.pack(side=tk.RIGHT, padx=2)

    # ------------------------------------------------------------
    def _update_status(self):
        if not self.preview_active:
            self.lbl_status.config(
                text=self._t("preset_status_preview_off", "Preview off"),
                fg="gray")
            return

        oi, si = self._get_selected()
        if oi is None or oi >= len(self.outfits):
            self.lbl_status.config(
                text=self._t("preset_status_preview_on", "Preview active — select an outfit or step"),
                fg="#b9770e")
            return

        outfit = self.outfits[oi]
        if self.preview_mode == "cycle":
            self.lbl_status.config(
                text=self._t("preset_status_cycle_preview",
                             "Cycle preview: Outfit {} ({} steps). Ctrl+Z / Ctrl+X in game.").format(
                    outfit["number"], len(outfit["steps"])),
                fg="#b9770e")
        else:
            if si is not None and si < len(outfit["steps"]):
                step_num = outfit["steps"][si]["index"]
                self.lbl_status.config(
                    text=self._t("preset_status_preview_step",
                                 "Preview: Outfit {} Step {}. Press F10 in game, then Clear preview.").format(
                        outfit["number"], step_num),
                    fg="#b9770e")
            else:
                self.lbl_status.config(
                    text=self._t("preset_status_preview_on", "Preview active"),
                    fg="#b9770e")
                    
    # ------------------------------------------------------------
    def _populate_tree(self):
        self.tree_outfits.delete(*self.tree_outfits.get_children())
        if not self.outfits:
            self.tree_outfits.insert("", "end", iid="__empty__",
                                     text=self._t("preset_no_outfits", "(no outfit files found)"))
            return
        for oi, outfit in enumerate(self.outfits):
            oid = f"outfit_{oi}"
            self.tree_outfits.insert("", "end", iid=oid,
                                     text=f"Outfit {outfit['number']}  ({outfit['file_name']})",
                                     open=True)
            for si, step in enumerate(outfit["steps"]):
                self.tree_outfits.insert(oid, "end", iid=f"{oid}_step_{si}",
                                         text=self._t("preset_step_label", "Step {}").format(step["index"]))

    # ------------------------------------------------------------
    def _get_selected(self):
        """Возвращает (outfit_idx, step_idx) или (None, None)."""
        sel = self.tree_outfits.selection()
        if not sel:
            return None, None
        iid = sel[0]
        m = re.match(r'^outfit_(\d+)(?:_step_(\d+))?$', iid)
        if not m:
            return None, None
        oi = int(m.group(1))
        si = int(m.group(2)) if m.group(2) is not None else None
        return oi, si

    # ------------------------------------------------------------
    def _on_tree_select(self, event=None):
        oi, si = self._get_selected()
        self.tree_vars.delete(*self.tree_vars.get_children())
        if oi is None or oi >= len(self.outfits):
            self._update_status()
            return

        outfit = self.outfits[oi]
        if si is not None and si < len(outfit["steps"]):
            for var, value in outfit["steps"][si]["vars"]:
                self.tree_vars.insert("", "end", values=(var, value))

        # Автообновление preview при клике, если превью активно.
        # Режим определяется по выбору: шаг → simple, outfit → cycle.
        if self.preview_active and self.ini_file_path:
            if si is not None:
                self.preview_mode = "simple"
            else:
                self.preview_mode = "cycle"
            self._apply_current_preview()

        self._update_status()

    # ------------------------------------------------------------
    def _on_var_double_click(self, event):
        item = self.tree_vars.identify_row(event.y)
        col = self.tree_vars.identify_column(event.x)
        if not item or col != "#2":
            return
        oi, si = self._get_selected()
        if oi is None or si is None:
            return
        values = self.tree_vars.item(item, "values")
        if not values:
            return
        var_name, old_value = values[0], values[1]

        new_value = simpledialog.askstring(
            self._t("preset_edit_title", "Edit value"),
            self._t("preset_edit_prompt", "New value for {}:").format(var_name),
            initialvalue=old_value,
            parent=self,
        )
        if new_value is None:
            return
        new_value = new_value.strip()
        if new_value == old_value:
            return

        if update_step_var(self.outfits[oi], si, var_name, new_value):
            self.tree_vars.item(item, values=(var_name, new_value))
            # Обновить preview, если активно
            if self.preview_active and self.ini_file_path:
                self._apply_current_preview()
    # ------------------------------------------------------------
    def _on_add_step(self):
        oi, _ = self._get_selected()
        if oi is None:
            messagebox.showinfo(self._t("preset_msg_title", "Info"),
                                self._t("preset_msg_select_outfit", "Select an outfit first."), parent=self)
            return
        if not self.outfits[oi]["steps"]:
            messagebox.showinfo(self._t("preset_msg_title", "Info"),
                                self._t("preset_msg_no_steps_to_dup", "This outfit has no steps to duplicate."), parent=self)
            return
        duplicate_last_step(self.outfits[oi])
        self._populate_tree()
        # Выделяем новый шаг
        new_si = len(self.outfits[oi]["steps"]) - 1
        self.tree_outfits.selection_set(f"outfit_{oi}_step_{new_si}")
        self._on_tree_select()

    # ------------------------------------------------------------
    def _on_del_step(self):
        oi, si = self._get_selected()
        if oi is None or si is None:
            messagebox.showinfo(self._t("preset_msg_title", "Info"),
                                self._t("preset_msg_select_step", "Select a step first."), parent=self)
            return
        if len(self.outfits[oi]["steps"]) <= 1:
            messagebox.showinfo(self._t("preset_msg_title", "Info"),
                                self._t("preset_msg_cannot_del_last", "Cannot delete the last step in an outfit."), parent=self)
            return
        step_num = self.outfits[oi]["steps"][si]["index"]
        if not messagebox.askyesno(self._t("preset_confirm_title", "Confirm"),
                                    self._t("preset_confirm_del_step", "Delete step {} from Outfit {}?").format(
                                        step_num, self.outfits[oi]["number"]),
                                    parent=self):
            return
        delete_step(self.outfits[oi], si)
        self._clear_preview_silently()        
        self._populate_tree()
        self.tree_vars.delete(*self.tree_vars.get_children())

    # ------------------------------------------------------------
    def _on_del_outfit(self):
        oi, _ = self._get_selected()
        if oi is None:
            messagebox.showinfo(self._t("preset_msg_title", "Info"),
                                self._t("preset_msg_select_outfit", "Select an outfit first."), parent=self)
            return
        if not messagebox.askyesno(self._t("preset_confirm_title", "Confirm"),
                                    self._t("preset_confirm_del_outfit", "Delete Outfit {} entirely?").format(
                                        self.outfits[oi]["number"]),
                                    parent=self):
            return

        outfit = self.outfits[oi]
        filepath = os.path.join(self.mod_path, outfit["file_name"])
        if os.path.exists(filepath):
            try:
                os.remove(filepath)
            except Exception as e:
                messagebox.showerror(self._t("preset_msg_title", "Info"), str(e), parent=self)
                return

        # Файл удалён СРАЗУ с диска — синхронизируем snapshot, чтобы не было
        # ложного предупреждения "есть несохранённые изменения" при закрытии.
        # Остальные изменения (значения, добавленные/удалённые шаги) остаются
        # в памяти и будут корректно обработаны через _has_unsaved_changes().
        for i, orig in enumerate(self.original_snapshot):
            if orig["file_name"] == outfit["file_name"]:
                del self.original_snapshot[i]
                break

        del self.outfits[oi]
        self._clear_preview_silently()
        self.log_func(self._t("preset_log_outfit_deleted","Preset manager: {} deleted from disk.").format(outfit["file_name"]))
        self._populate_tree()
        self.tree_vars.delete(*self.tree_vars.get_children())

    # ------------------------------------------------------------
    def _on_save(self):
        try:
            save_all_outfits(self.outfits, self.mod_path)
            if self.on_after_save_cb:
                self.on_after_save_cb()
            self.original_snapshot = copy.deepcopy(self.outfits)
            self.log_func(self._t("preset_log_saved", "Preset manager: changes saved."))
            messagebox.showinfo(self._t("preset_msg_title", "Info"),
                                self._t("preset_msg_saved", "Changes saved to outfit files."), parent=self)
        except Exception as e:
            messagebox.showerror(self._t("preset_msg_title", "Info"), str(e), parent=self)

    # ------------------------------------------------------------
    def _apply_current_preview(self):
        """Применяет preview к INI согласно текущему выбору и режиму."""
        oi, si = self._get_selected()
        if oi is None or oi >= len(self.outfits):
            return

        outfit = self.outfits[oi]

        if self.preview_mode == "cycle":
            steps = outfit["steps"]
            if not steps:
                return
            all_steps = [list(step["vars"]) for step in steps]
            success = preview_system.apply_cycle_preview(
                self.ini_file_path, all_steps,
                preview_system.PREVIEW_KEY, preview_system.PREVIEW_BACK_KEY)
            if success:
                self.log_func(self._t("preset_log_cycle_preview_applied",
                                      "Cycle preview applied: Outfit {} ({} steps). "
                                      "Use Ctrl+Z / Ctrl+X in game.").format(
                    outfit["number"], len(steps)))
            else:
                self.log_func(self._t("preset_log_preview_error",
                                      "Preview failed to apply to INI."))
        else:
            # simple
            if si is None or si >= len(outfit["steps"]):
                return
            step = outfit["steps"][si]
            success = preview_system.apply_preview(self.ini_file_path, step["vars"])
            if success:
                self.log_func(self._t("preset_log_preview_applied",
                                      "Preview applied: Outfit {} Step {}").format(
                    outfit["number"], step["index"]))
            else:
                self.log_func(self._t("preset_log_preview_error",
                                      "Preview failed to apply to INI."))
                                  
    def _on_preview(self):
        if not self.ini_file_path:
            messagebox.showerror(
                self._t("preset_msg_title", "Info"),
                self._t("preset_msg_no_ini",
                        "No INI file selected on Tab 1. Preview requires an INI."),
                parent=self)
            return

        oi, si = self._get_selected()
        if oi is None or oi >= len(self.outfits):
            messagebox.showinfo(
                self._t("preset_msg_title", "Info"),
                self._t("preset_msg_select_outfit_or_step",
                        "Select an outfit or a step first."),
                parent=self)
            return

        if si is None:
            # Выбран outfit → cycle preview
            if not self.outfits[oi]["steps"]:
                messagebox.showinfo(
                    self._t("preset_msg_title", "Info"),
                    self._t("preset_msg_outfit_empty",
                            "This outfit has no steps to preview."),
                    parent=self)
                return
            self.preview_mode = "cycle"
        else:
            # Выбран шаг → simple preview
            self.preview_mode = "simple"

        self.preview_active = True
        self._apply_current_preview()
        self._update_status()

    def _on_clear_preview(self):
        if not self.ini_file_path:
            return
        if preview_system.clear_preview(self.ini_file_path):
            self.log_func(self._t("preset_log_preview_cleared",
                                  "Preset manager: preview cleared from INI."))
        self.preview_active = False
        self.preview_mode = None
        self._update_status()

    # ------------------------------------------------------------
    def _has_unsaved_changes(self):
        return self.outfits != self.original_snapshot

    def _clear_preview_silently(self, reason_key="preset_log_preview_cleared_structure",
                                reason_default="Preview cleared (structure changed). Press ▶ to re-apply."):
        if self.preview_active and self.ini_file_path:
            preview_system.clear_preview(self.ini_file_path)
            self.preview_active = False
            self.preview_mode = None
            self._update_status()
            self.log_func(self._t(reason_key, reason_default))

    def _on_close(self):
        if self._has_unsaved_changes():
            if not messagebox.askyesno(
                self._t("preset_confirm_title", "Confirm"),
                self._t("preset_msg_unsaved",
                        "You have unsaved changes. They will be lost if you close the window. Continue?"),
                parent=self,
            ):
                return

        if self.preview_active and self.ini_file_path:
            preview_system.clear_preview(self.ini_file_path)
            self.preview_mode = None
            self.log_func(self._t("preset_log_preview_auto_cleared",
                                  "Preset manager: preview auto-cleared on window close."))

        self.destroy()
# ============================================================
# ТОЧКА ВХОДА
# ============================================================

def open_window(parent, mod_path, ini_file_path, log_func, L, on_after_save_cb=None):
    """Открывает окно менеджера пресетов."""
    if not mod_path or not os.path.isdir(mod_path):
        messagebox.showerror(L.get("msg_error", "Error"),
                             L.get("msg_mod_path_not_found", "Mod path not found."),
                             parent=parent)
        return

    # Если окно уже открыто — поднять наверх
    for w in parent.winfo_children():
        if isinstance(w, PresetManagerWindow) and w.winfo_exists():
            w.lift()
            w.focus_set()
            return

    PresetManagerWindow(parent, mod_path, ini_file_path, log_func, L, on_after_save_cb)