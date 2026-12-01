"""Hover explanations for DANTE buttons (Claude reference). / Пояснення при наведенні на кнопки Данте (еталон Claude)."""

TIPS = {
    "theme": {"uk": "Змінити вигляд вікна: світлий, темний або як у Windows.",
              "en": "Change the window look: light, dark or the same as Windows."},
    "folder_btn": {"uk": "Вибрати теку проєкту, з якою працюватиме Данте.",
                   "en": "Choose the project folder DANTE will work in."},
    "open_folder": {"uk": "Відкрити теку проєкту в Провіднику, щоб подивитися файли.",
                    "en": "Open the project folder in Explorer to look at the files."},
    "run": {"uk": "Виконати завдання зараз: Данте пише код крок за кроком і перевіряє тестами.",
            "en": "Do the task now: DANTE writes the code step by step and checks it with tests."},
    "plan": {"uk": "Лише скласти план кроків. Нічого не змінюється, поки ви не погодите план.",
             "en": "Only write a plan of steps. Nothing changes until you approve the plan."},
    "approve": {"uk": "Погодити складений план, щоб Данте міг його виконати.",
                "en": "Accept the written plan so that DANTE can carry it out."},
    "do": {"uk": "Виконати погоджений план від першого кроку до останнього.",
           "en": "Carry out the approved plan from the first step to the last."},
    "stop": {"uk": "Безпечно зупинити поточну роботу. Зроблене лишається, його можна відкотити.",
             "en": "Stop the current work safely. What is done stays and can be rolled back."},
    "test_btn": {"uk": "Запустити тести проєкту й показати, що проходить, а що ні.",
                 "en": "Run the project tests and show what passes and what fails."},
    "undo": {"uk": "Відкотити останній крок (через git), якщо результат не сподобався.",
             "en": "Roll back the last step (with git) if you do not like the result."},
    "history": {"uk": "Показати попередні завдання та їхні результати.",
                "en": "Show past tasks and their results."},
    "journal": {"uk": "Відкрити журнал: які моделі що робили і скільки це тривало.",
                "en": "Open the audit log: which models did what and how long it took."},
    "wallet": {"uk": "Витрати на платні моделі. Звичайно Данте працює безкоштовно.",
               "en": "Spending on paid models. Normally DANTE works for free."},
    "ping": {"uk": "Перевірити, які моделі зараз на зв'язку і відповідають.",
             "en": "Check which models are online and answering right now."},
    "models_btn": {"uk": "Додати нову модель або вибрати, якими моделями працювати.",
                   "en": "Add a new model or choose which models to work with."},
    "github_btn": {"uk": "Викласти проєкт на GitHub (перед тим Данте перевіряє, чи немає ключів).",
                   "en": "Publish the project to GitHub (DANTE first checks that no keys leak)."},
    "flash_to": {"uk": "Скопіювати ваші ключі моделей на флешку для іншого ПК.",
                 "en": "Copy your model keys to a USB stick for another PC."},
    "flash_from": {"uk": "Завантажити ключі моделей з флешки на цей ПК.",
                   "en": "Load model keys from a USB stick onto this PC."},
    "keys": {"uk": "Показати всі клавіші швидкого доступу Данте.",
             "en": "Show all DANTE keyboard shortcuts."},
    "more_btn": {"uk": "Меню з рідше потрібними кнопками: гаманець, моделі, GitHub, ключі.",
                 "en": "Menu with the less used buttons: wallet, models, GitHub, keys."},
}


def tip(lang, key) -> str:
    """Text in that language, else English, else "". / Текст мовою, інакше англійською, інакше порожньо."""
    d = TIPS.get(key)
    if not d:
        return ""
    return d.get(lang) or d.get("en", "")


class _TkWindow:
    """Small frameless window with a wrapped label. / Маленьке вікно без рамки з написом."""
    def __init__(self, master):
        self.master, self.top = master, None

    def show(self, text, x, y):
        import tkinter as tk
        self.hide()
        self.top = tk.Toplevel(self.master)
        self.top.wm_overrideredirect(True)
        self.top.wm_geometry(f"+{x}+{y}")
        tk.Label(self.top, text=text, justify="left", wraplength=320, background="#ffffe8",
                 relief="solid", borderwidth=1, padx=8, pady=5).pack()

    def hide(self):
        if self.top is not None:
            try:
                self.top.destroy()
            except Exception:
                pass
            self.top = None


class Tooltip:
    """Shows text after delay_ms while the mouse rests on the widget. / Показує текст після затримки."""
    def __init__(self, widget, text, delay_ms=500, make_window=None):
        self.w, self.text, self.delay = widget, text, delay_ms
        self.win = (make_window or (lambda: _TkWindow(widget)))()
        self._id = None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<ButtonPress>", self._leave, add="+")

    def _value(self):
        return self.text() if callable(self.text) else self.text

    def _enter(self, _e=None):
        self._cancel()
        self._id = self.w.after(self.delay, self.show)

    def _cancel(self):
        if self._id is not None:
            self.w.after_cancel(self._id)
            self._id = None

    def _leave(self, _e=None):
        self._cancel()
        self.win.hide()

    def show(self):
        self._id = None
        t = self._value()
        if t:
            self.win.show(t, self.w.winfo_rootx() + 12, self.w.winfo_rooty() + self.w.winfo_height() + 6)
