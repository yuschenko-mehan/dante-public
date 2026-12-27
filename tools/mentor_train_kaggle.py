"""mentor_train_kaggle.py — LoRA training of a small coder for DANTE on a FREE cloud GPU (Kaggle or Colab, T4 16 GB).

mentor_train_kaggle.py — донавчання малої моделі-кодера для Данте на БЕЗКОШТОВНІЙ хмарній відеокарті
(Kaggle або Colab, T4 16 ГБ). НЕ для запуску на ПК чи ноутбуці автора.

EN: The author runs this himself in a Kaggle/Colab notebook (his own account), only after `python -m dante.mentor
    status` says there is enough data. Steps: upload dataset/sft.jsonl, run the cells below, download the GGUF,
    then on the laptop: Modelfile from `python -m dante.mentor modelfile`, a bench run, `python -m dante.mentor gate`.
    The model is switched only if the gate says yes AND the author says "так".
UA: Запускає сам автор у блокноті Kaggle/Colab (власний обліковий запис), лише коли `python -m dante.mentor status`
    каже, що даних досить. Кроки: завантажити dataset/sft.jsonl, виконати клітинки нижче, скачати GGUF, далі на
    ноутбуці: Modelfile з `python -m dante.mentor modelfile`, замір на наборі задач, `python -m dante.mentor gate`.
    Модель замінюється лише якщо ворота кажуть «так» І Микола каже «так».

Notebook cells / клітинки блокнота (copy one by one / копіювати по одній):

    # 1. packages (in the cloud notebook only) / пакети (лише в хмарному блокноті)
    !pip install -q unsloth trl datasets

    # 2. train / навчання
    !python mentor_train_kaggle.py --data sft.jsonl --base unsloth/Qwen3.5-4B --out dante-4b-lora

    # 3. the GGUF file appears in dante-4b-lora/gguf/ ; download it / скачати GGUF

Defaults are deliberately small (1 epoch, rank 16, 2048 tokens) so it fits a free T4 session.
Типові значення навмисно малі, щоб влізти в безкоштовну сесію T4.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_rows(path: str, limit: int | None = None) -> list[dict]:
    """EN: read sft.jsonl rows that have system/user/assistant messages. UA: прочитати рядки sft.jsonl."""
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except ValueError:
            continue
        msgs = item.get("messages") if isinstance(item, dict) else None
        if not msgs or msgs[-1].get("role") != "assistant" or not msgs[-1].get("content"):
            continue
        rows.append({"messages": msgs})
        if limit and len(rows) >= limit:
            break
    return rows


def split(rows: list[dict], eval_share: float = 0.1) -> tuple[list[dict], list[dict]]:
    """EN: keep every 10th row for evaluation (deterministic). UA: кожен 10-й рядок — для перевірки."""
    step = max(2, round(1 / eval_share)) if eval_share > 0 else 0
    if not step:
        return rows, []
    train = [r for i, r in enumerate(rows) if i % step != step - 1]
    ev = [r for i, r in enumerate(rows) if i % step == step - 1]
    return train, ev


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - runs only on a cloud GPU
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--base", default="unsloth/Qwen3.5-4B")
    ap.add_argument("--out", default="dante-lora")
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--max-len", type=int, default=2048)
    ap.add_argument("--quant", default="q4_k_m", help="GGUF quantization for Ollama")
    args = ap.parse_args(argv)

    rows = load_rows(args.data)
    if len(rows) < 50:
        print(f"Too few rows ({len(rows)}). Collect more first. / Замало рядків, спершу зберіть більше.")
        return 1
    train, ev = split(rows)

    from datasets import Dataset
    from trl import SFTConfig, SFTTrainer
    from unsloth import FastLanguageModel

    model, tok = FastLanguageModel.from_pretrained(args.base, max_seq_length=args.max_len, load_in_4bit=True)
    model = FastLanguageModel.get_peft_model(model, r=args.rank, lora_alpha=args.rank, lora_dropout=0.0,
                                             target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                                                             "gate_proj", "up_proj", "down_proj"])

    def fmt(batch):
        return {"text": [tok.apply_chat_template(m, tokenize=False) for m in batch["messages"]]}

    ds_train = Dataset.from_list(train).map(fmt, batched=True)
    ds_eval = Dataset.from_list(ev).map(fmt, batched=True) if ev else None
    trainer = SFTTrainer(model=model, tokenizer=tok, train_dataset=ds_train, eval_dataset=ds_eval,
                         args=SFTConfig(output_dir=args.out, num_train_epochs=args.epochs,
                                        per_device_train_batch_size=2, gradient_accumulation_steps=4,
                                        learning_rate=2e-4, logging_steps=10, save_strategy="no",
                                        dataset_text_field="text", max_seq_length=args.max_len))
    trainer.train()
    if ds_eval is not None:
        print("eval:", trainer.evaluate())
    model.save_pretrained_gguf(str(Path(args.out) / "gguf"), tok, quantization_method=args.quant)
    print(f"Done. GGUF in {Path(args.out) / 'gguf'} / Готово.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
