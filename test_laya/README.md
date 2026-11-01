# Laya Misconception Classification Test Suite

This folder is an isolated evaluation environment for testing **Laya** (`convaiinnovations/laya`), an open-source, non-autoregressive "System One" decision model developed by Convai Innovations (Apache 2.0).

---

## 1. Do You Need to Manually Download Weights?

### **Short Answer: No!**
When you run the test script or use Laya in Python, the Hugging Face `transformers` library will **automatically download** and cache the model weights directly from the official repository into your local cache (`C:\Users\<YourUser>\.cache\huggingface\hub\`).

### **Manual Download (Optional / Offline Mode):**
If you prefer to download the model files manually (for offline usage or faster transfers):
- **Model Hub Page**: [https://huggingface.co/convaiinnovations/laya](https://huggingface.co/convaiinnovations/laya)
- **Direct Files Tree**: [https://huggingface.co/convaiinnovations/laya/tree/main](https://huggingface.co/convaiinnovations/laya/tree/main)

Key files in the repository:
1. `model.safetensors` (model weights)
2. `config.json` (model architecture configuration)
3. `tokenizer.json` and `tokenizer_config.json` (vocabulary and tokenizer)

If downloaded manually to a local folder (e.g., `test_laya/weights/`), you can point the script directly to that folder:
```python
router = Router(model_id_or_path="./test_laya/weights")
```

---

## 2. Requirements & Installation

In this project, dependencies are managed via `uv`:
```bash
uv pip install laya
```
*(Dependencies installed: `torch`, `transformers`, `tokenizers`, `safetensors`, `laya`)*

---

## 3. Running the Test Suite

Run the isolated benchmark script:
```bash
.\.venv\Scripts\python.exe test_laya/test_misconception_classification.py
```

This script evaluates:
1. **Off-by-One Error** in Binary Search.
2. **Missing Recursion Base Case** (Infinite Recursion).
3. **Broken Pointer Reversal** in Linked Lists.
4. **Time Complexity Overestimation** (Claiming a simple loop is $O(N^2)$).
5. **Clean/Correct Solution** (Verifying false-positive rejection).

For each test case, the script measures:
- **Decision Choice**: Selected misconception label.
- **Calibrated Confidence**: Confidence probability score (0.0 to 1.0).
- **Severity Score**: Assessed severity scale (1 to 5).
- **Inference Latency**: Execution time in milliseconds (ms).
