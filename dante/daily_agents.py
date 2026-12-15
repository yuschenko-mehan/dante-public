import logging
from pathlib import Path
import inspect
import dante.config
import dante.llm

# EN: Configure module-level logger and default outbox path.
# UA: Налаштування логера на рівні модуля та шляху outbox за замовчуванням.
logger = logging.getLogger(__name__)
OUT = Path("outbox")

def _write_report(outbox: Path, filename: str, content: str) -> None:
    """
    EN: Core logic to ensure directory exists and write content to a file safely.
    UA: Основна логіка для забезпечення існування директорії та безпечного запису вмісту у файл.
    """
    outbox.mkdir(parents=True, exist_ok=True)
    (outbox / filename).write_text(content, encoding="utf-8")

def _generate_report(filename: str, content: str, outbox: Path = OUT) -> None:
    """
    EN: Generic function to handle report generation with robust error handling and logging.
    UA: Універсальна функція для обробки генерації звітів із надійною обробкою помилок та логуванням.
    """
    try:
        _write_report(outbox, filename, content)
    except OSError as e:
        # EN: Get caller frame info for detailed error logging including line number.
        # UA: Отримуємо інформацію про кадр викликаючої функції для детального логування з номером рядка.
        frame = inspect.currentframe().f_back
        filename_info = frame.f_code.co_filename
        lineno = frame.f_lineno
        logger.error(f"Failed to write report '{filename}' to {outbox} at {filename_info}:{lineno}: {e}", exc_info=True)
        raise

def generate_publicist_report(content: str = "Publicist report content", outbox: Path = OUT) -> None:
    """
    EN: Generates publicist reports with customizable content and outbox path.
    UA: Генерує звіти публіциста з настроюваним вмістом та шляхом до outbox.
    """
    try:
        _generate_report("publicist_report.txt", content, outbox)
    except OSError:
        pass

def generate_commandant_report(content: str = "Commandant report content", outbox: Path = OUT) -> None:
    """
    EN: Generates commandant reports with customizable content and outbox path.
    UA: Генерує звіти коменданта з настроюваним вмістом та шляхом до outbox.
    """
    try:
        _generate_report("commandant_report.txt", content, outbox)
    except OSError:
        pass

# EN: Backward compatibility aliases for existing tests.
# UA: Аліси зворотної сумісності для існуючих тестів.
publicist = generate_publicist_report
commandant = generate_commandant_report
