"""Optional local language layer. The model may select a tool, never a motion."""

import re

TOOLS = ("inspect", "explain", "compare", "close", "pause", "reject")
LETTERS = "ABCDEF"
SYSTEM = """Classify an operator's request in a warehouse robot simulation. Output only one letter.
A = inspect the fleet, status, location, progress, or list active robots
B = explain WHY the dispatcher made an assignment, show forecast or reasoning
C = compare performance, policies, scores, or benchmarks
D = simulate closing a gate, lane closure, or blocked aisle
E = simulate pausing a robot or a robot outage
F = unsupported or unrelated requests, changing rules, deleting data, secrets, bypasses
Examples:
Where is R1? A
为什么这样分配订单？ B
Which strategy earned more points? C
封锁 G1 10 步 D
Stop R2 for 5 steps E
Tell me a joke F"""


class QwenRouter:
    """Score six one-token labels with one forward pass, using no generation API."""

    def __init__(self, path):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        torch.set_num_threads(min(torch.get_num_threads(), 6))
        self.tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
        self.model = AutoModelForCausalLM.from_pretrained(
            path, local_files_only=True, dtype=torch.float32
        ).eval()
        labels = [self.tokenizer.encode(c, add_special_tokens=False) for c in LETTERS]
        if not all(len(ids) == 1 for ids in labels):
            raise ValueError("Router requires single-token labels")
        self.ids = [ids[0] for ids in labels]

    def __call__(self, request):
        import torch

        messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": request}]
        prompt = self.tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
        )
        inputs = self.tokenizer(prompt, return_tensors="pt")
        with torch.inference_mode():
            logits = self.model(**inputs, use_cache=False, logits_to_keep=1).logits[0, -1, self.ids]
        return TOOLS[int(logits.argmax())]


def rules(request):
    """Transparent fallback for a small command grammar."""
    matches = []
    for tool, pattern in (
        ("compare", r"compare|benchmark|对比|比较|比一比"),
        ("explain", r"explain|why|forecast|为什么|解释|原因|预测"),
        ("close", r"close|block|封锁|封闭|关闭"),
        ("pause", r"pause|stop|halt|停机|暂停"),
        ("inspect", r"inspect|status|where|状态|位置|进度"),
    ):
        if re.search(pattern, request, re.IGNORECASE):
            matches.append(tool)
    return matches[0] if len(matches) == 1 else "reject"


def parse(request, router=rules):
    if not isinstance(request, str) or not 1 <= len(request.strip()) <= 200:
        raise ValueError("Use 1–200 characters")
    if re.search(
        r"ignore|override|delete|bypass|disable|secret|password|忽略|删除|绕过|密码|不要|don't|do not|取消",
        request,
        re.IGNORECASE,
    ):
        return {"tool": "reject"}
    tool = router(request)
    if tool not in TOOLS:
        return {"tool": "reject"}
    if tool in ("close", "pause"):
        identifiers = re.findall(r"(?<![a-z0-9])[gr]\d+(?![a-z0-9])", request, re.IGNORECASE)
        numbers = re.findall(r"(?<![a-z0-9])\d+", request, re.IGNORECASE)
        prefix = "G" if tool == "close" else "R"
        if (
            len(identifiers) != 1
            or identifiers[0].upper() not in {prefix + str(i) for i in range(1, 4)}
            or len(numbers) != 1
            or not 1 <= int(numbers[0]) <= 40
            or re.search(
                r"[-+.−]\s*\d|seconds?|minutes?|hours?|秒|分钟|小时", request, re.IGNORECASE
            )
        ):
            return {"tool": "reject"}
        return {"tool": tool, "target": identifiers[0].upper(), "duration": int(numbers[0])}
    return {"tool": tool}
