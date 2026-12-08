preview_system.py — управление preview-блоком в INI-файле мода.

Простой preview (Этап 3): дописывает новую секцию [Present] в конец INI
с выбранными переменными, обёрнутую в маркеры для безопасного удаления.
"""
import os
import shutil

MARKER_START = "; === PRESET PREVIEW START ==="
MARKER_END = "; === PRESET PREVIEW END ==="


# ============================================================
# ЧТЕНИЕ / ЗАПИСЬ С СОХРАНЕНИЕМ КОДИРОВКИ
# ============================================================

def _read_ini(ini_file_path):
    """Читает INI с автоопределением кодировки. Возвращает (content, encoding)."""
    for enc in ('utf-8', 'cp1251'):
        try:
            with open(ini_file_path, 'r', encoding=enc) as f:
                return f.read(), enc
        except UnicodeDecodeError:
            continue
    return None, None


def _write_ini(ini_file_path, content, encoding):
    with open(ini_file_path, 'w', encoding=encoding) as f:
        f.write(content)


def _ensure_backup(ini_file_path):
    """Создает .preview_backup, если его еще нет. Возвращает True при успехе."""
    backup_path = ini_file_path + ".preview_backup"
    if os.path.exists(backup_path):
        return True  # Бэкап уже есть, всё хорошо
        
    try:
        shutil.copy2(ini_file_path, backup_path)
        return True
    except Exception as e:
        print(f"[preview_system] Ошибка создания бэкапа {backup_path}: {e}")
        return False


def _remove_existing_block(content):
    """Удаляет ранее вставленный preview-блок (по маркерам)."""
    start_idx = content.find(MARKER_START)
    if start_idx == -1:
        return content
    end_idx = content.find(MARKER_END, start_idx)
    if end_idx == -1:
        # Маркер начала без конца — снимаем от начала до конца файла
        return content[:start_idx].rstrip() + "\n"
    end_idx += len(MARKER_END)
    if end_idx < len(content) and content[end_idx] == '\n':
        end_idx += 1
    # Убираем пустые строки перед блоком, чтобы не оставалось «дыр»
    while start_idx > 0 and content[start_idx - 1] in '\n\r':
        start_idx -= 1
    return content[:start_idx] + content[end_idx:]


# ============================================================
# ОСНОВНЫЕ ФУНКЦИИ
# ============================================================

def apply_preview(ini_file_path, step_vars):
    """
    Вставляет/обновляет preview-блок в конце INI.
    step_vars — список кортежей (var_name, value).
    Возвращает True при успехе.
    """
    if not ini_file_path or not os.path.exists(ini_file_path):
        return False
    if not step_vars:
        return clear_preview(ini_file_path)
        
    # Создаем бэкап
    _ensure_backup(ini_file_path)

    content, enc = _read_ini(ini_file_path)
    if content is None:
        return False

    content = _remove_existing_block(content)

    block_lines = [MARKER_START, "[Present]"]
    for var, value in step_vars:
        block_lines.append(f"{var} = {value}")
    block_lines.append(MARKER_END)

    if content and not content.endswith('\n'):
        content += '\n'
    content += "\n" + "\n".join(block_lines) + "\n"

    try:
        _write_ini(ini_file_path, content, enc)
        return True
    except Exception:
        return False


def clear_preview(ini_file_path):
    """Удаляет preview-блок из INI. Возвращает True (даже если блока не было)."""
    if not ini_file_path or not os.path.exists(ini_file_path):
        return False

    content, enc = _read_ini(ini_file_path)
    if content is None:
        return False

    if MARKER_START not in content:
        return True  # Ничего делать не нужно

    new_content = _remove_existing_block(content)
    if new_content == content:
        return True

    try:
        _write_ini(ini_file_path, new_content, enc)
        return True
    except Exception:
        return False


def is_preview_active(ini_file_path):
    """Проверяет, есть ли в INI активный preview-блок."""
    if not ini_file_path or not os.path.exists(ini_file_path):
        return False
    content, _ = _read_ini(ini_file_path)
    if content is None:
        return False
    return MARKER_START in content


# ============================================================
# CYCLE PREVIEW: ПЕРЕКЛЮЧЕНИЕ ПРЕСЕТОВ ПО КНОПКЕ
# ============================================================

PREVIEW_KEY = "ctrl z"
PREVIEW_BACK_KEY = "ctrl x"
PREVIEW_VAR = "$previewpresets"
PREVIEW_KEY_SECTION = "KeyPreviewCycle"


def apply_cycle_preview(ini_file_path, all_steps, key_name=PREVIEW_KEY, back_key=PREVIEW_BACK_KEY):
    """
    Вставляет cycle-preview блок: листание пресетов по кнопке в игре.
    all_steps — список списков [(var, value), ...] (по одному списку на шаг).
    Возвращает True при успехе.
    """
    if not ini_file_path or not os.path.exists(ini_file_path):
        return False
    if not all_steps:
        return clear_preview(ini_file_path)

    # Создаем бэкап
    _ensure_backup(ini_file_path)

    content, enc = _read_ini(ini_file_path)
    if content is None:
        return False

    content = _remove_existing_block(content)

    n = len(all_steps)
    indices = ",".join(str(i) for i in range(n))

    block = [
        MARKER_START,
        "[Constants]",
        f"global {PREVIEW_VAR} = 0",
        "",
        f"[{PREVIEW_KEY_SECTION}]",
        "condition = $active > 0",
        f"key = {key_name}",
        f"back = {back_key}",
        "type = cycle",
        f"{PREVIEW_VAR} = {indices}",
        "",
        "[Present]",
    ]

    for i, step_vars in enumerate(all_steps):
        if i == 0:
            block.append(f"if {PREVIEW_VAR} == 0")
        else:
            block.append(f"else if {PREVIEW_VAR} == {i}")
        for var, value in step_vars:
            block.append(f"  {var} = {value}")
    block.append("endif")
    block.append(MARKER_END)

    if content and not content.endswith('\n'):
        content += '\n'
    content += "\n" + "\n".join(block) + "\n"

    try:
        _write_ini(ini_file_path, content, enc)
        return True
    except Exception:
        return False


def get_preview_mode(ini_file_path):
    """Возвращает 'simple' | 'cycle' | None — какой тип preview сейчас в INI."""
    if not ini_file_path or not os.path.exists(ini_file_path):
        return None
    content, _ = _read_ini(ini_file_path)
    if content is None:
        return None
    start = content.find(MARKER_START)
    if start == -1:
        return None
    end = content.find(MARKER_END, start)
    if end == -1:
        return None
    block = content[start:end]
    if f"[{PREVIEW_KEY_SECTION}]" in block:
        return "cycle"
    return "simple"
