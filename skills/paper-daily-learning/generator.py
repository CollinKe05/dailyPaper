#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime
from html import unescape
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATHS = [BASE_DIR / "config.json", BASE_DIR / "config.example.json"]
RECOMMENDATIONS_DIR = BASE_DIR / "recommendations"
HF_PAPERS_URL = "https://huggingface.co/papers"
HF_API_URL = "https://huggingface.co/api/papers/{paper_id}"
REQUEST_TIMEOUT = 20
MAX_PAPERS = 30


def eprint(message: str) -> None:
    print(message, file=sys.stderr)


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return " ".join(unescape(value).split())
    if isinstance(value, (list, tuple)):
        return " ".join(normalize_text(item) for item in value if item)
    if isinstance(value, dict):
        for key in ("name", "title", "fullName", "username"):
            nested = value.get(key)
            if nested:
                return normalize_text(nested)
        return ""
    return " ".join(str(value).split())


def ensure_list_of_strings(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, list):
        result = []
        for item in value:
            text = normalize_text(item)
            if text:
                result.append(text)
        return result
    text = normalize_text(value)
    return [text] if text else []


def parse_date(value: str) -> str:
    if not value:
        return "未知"
    cleaned = value.strip()
    for parser in (
        lambda raw: datetime.fromisoformat(raw.replace("Z", "+00:00")),
        lambda raw: datetime.strptime(raw[:10], "%Y-%m-%d"),
    ):
        try:
            return parser(cleaned).date().isoformat()
        except ValueError:
            continue
    return cleaned[:10] if len(cleaned) >= 10 else cleaned


def build_opener(proxy_url: str | None) -> urllib.request.OpenerDirector:
    handlers: list[Any] = []
    if proxy_url:
        handlers.append(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
    return urllib.request.build_opener(*handlers)


def fetch_json(opener: urllib.request.OpenerDirector, url: str, timeout: int) -> Any:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "paper-daily-learning/1.0",
            "Accept": "application/json,text/html;q=0.9,*/*;q=0.8",
        },
    )
    with opener.open(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return json.loads(response.read().decode(charset, errors="replace"))


def fetch_text(opener: urllib.request.OpenerDirector, url: str, timeout: int) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "paper-daily-learning/1.0",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    with opener.open(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def extract_paper_ids(html: str, limit: int) -> list[str]:
    matches = re.findall(r'href="/papers/([^"#?/]+)"', html)
    paper_ids: list[str] = []
    seen: set[str] = set()
    for raw_id in matches:
        paper_id = raw_id.strip()
        if not paper_id or paper_id in seen:
            continue
        seen.add(paper_id)
        paper_ids.append(paper_id)
        if len(paper_ids) >= limit:
            break
    return paper_ids


def load_config(path: Path | None) -> dict[str, Any]:
    candidate_paths = [path] if path else DEFAULT_CONFIG_PATHS
    for candidate in candidate_paths:
        if candidate and candidate.exists():
            with candidate.open("r", encoding="utf-8") as handle:
                return json.load(handle)
    return {
        "interest_keywords": [],
        "default_count": MAX_PAPERS,
        "language": "zh-CN",
        "beginner_friendly": True,
    }


@dataclass
class CategoryRule:
    section: str
    display_tags: list[str]
    keywords: list[str]
    interest_bonus: int


CATEGORY_RULES: list[CategoryRule] = [
    CategoryRule(
        section="LLM / Agents / RAG",
        display_tags=["LLM", "Agent", "RAG"],
        keywords=[
            "llm", "large language model", "language model", "agent", "rag", "retrieval",
            "tool use", "function calling", "memory", "planning", "reasoning", "alignment",
            "instruction", "prompt", "code generation",
        ],
        interest_bonus=12,
    ),
    CategoryRule(
        section="Embodied AI / Robotics / World Models",
        display_tags=["Embodied AI", "Robotics", "World Model"],
        keywords=[
            "embodied", "robot", "robotics", "vision-language-action", "vla", "world model",
            "policy learning", "manipulation", "navigation", "control", "simulation", "planner",
        ],
        interest_bonus=11,
    ),
    CategoryRule(
        section="Vision / Multimodal / Generation",
        display_tags=["Vision", "Multimodal", "Generation"],
        keywords=[
            "vision", "multimodal", "vision-language", "image", "video", "diffusion",
            "generation", "3d", "segmentation", "detection", "caption", "editing", "vlm",
        ],
        interest_bonus=10,
    ),
    CategoryRule(
        section="Efficient AI / Edge / Quantization / Serving",
        display_tags=["Efficient AI", "Edge AI", "Serving"],
        keywords=[
            "quantization", "quantized", "pruning", "distillation", "sparsity", "sparse",
            "compression", "efficient", "edge", "on-device", "tinyml", "serving", "inference",
            "decoding", "kv cache", "attention optimization", "memory optimization", "latency",
        ],
        interest_bonus=12,
    ),
    CategoryRule(
        section="Hardware / Systems",
        display_tags=["Hardware", "Systems"],
        keywords=[
            "gpu", "npu", "accelerator", "chip", "chiplet", "cuda", "kernel", "systems",
            "compiler", "runtime", "throughput", "memory bandwidth", "parallel", "fpga",
            "hardware",
        ],
        interest_bonus=10,
    ),
]

DEFAULT_SECTION = "Other Interesting Papers"
DEFAULT_TAGS = ["General ML"]

TERM_EXPLANATIONS = {
    "kv cache": "KV cache 是缓存历史 Key/Value 向量来减少重复计算、提升大模型推理速度的方法。",
    "quantization": "quantization 是把模型参数或激活从高精度压到低比特，以换取更低显存和更快推理。",
    "world model": "world model 是让模型学习环境变化规律，再用内部模拟帮助预测和决策。",
    "diffusion": "diffusion 是先向数据逐步加噪、再学习反向去噪生成内容的一类生成模型。",
    "rag": "RAG 是 Retrieval-Augmented Generation，把外部检索结果喂给模型后再生成答案。",
    "agent": "Agent 是能分解任务、调用工具并根据反馈持续迭代的大模型工作流。",
    "speculative decoding": "speculative decoding 是先用小模型猜测 token，再由大模型快速验收以提速。",
    "embodied": "Embodied AI 是让模型接入传感器和动作执行，在真实或模拟环境中完成任务。",
    "vla": "VLA 是 Vision-Language-Action，把视觉、语言和动作统一进同一个决策模型。",
    "multimodal": "multimodal 指模型同时理解多种模态，例如文本、图像、音频或视频。",
    "edge": "Edge AI 指模型部署在手机、摄像头、机器人等端侧设备上本地运行。",
}

STACK_HINTS = {
    "pytorch": "PyTorch",
    "transformer": "Transformer",
    "llm": "LLM",
    "rag": "RAG",
    "agent": "Agent framework",
    "diffusion": "Diffusion",
    "quantization": "Quantization",
    "cuda": "CUDA",
    "gpu": "GPU acceleration",
    "robot": "Robotics pipeline",
    "vision": "Computer Vision",
    "multimodal": "Multimodal modeling",
    "video": "Video generation",
}


@dataclass
class Paper:
    paper_id: str
    title: str
    upvotes: int
    summary: str
    authors: list[str]
    published_at: str
    paper_link: str
    source_link: str
    section: str = DEFAULT_SECTION
    tags: list[str] = field(default_factory=list)
    score: int = 0
    matched_terms: list[str] = field(default_factory=list)

    @property
    def combined_text(self) -> str:
        return f"{self.title}\n{self.summary}".lower()


def extract_first_available(payload: dict[str, Any], keys: list[str]) -> Any:
    for key in keys:
        if key in payload and payload.get(key) not in (None, ""):
            return payload.get(key)
    return None


def resolve_paper_link(payload: dict[str, Any]) -> str:
    direct = extract_first_available(
        payload,
        ["url", "paperUrl", "paperLink", "arxivUrl", "arxiv_link", "pdfUrl", "pdf"],
    )
    if isinstance(direct, str) and direct.strip():
        return direct.strip()

    paper = payload.get("paper")
    if isinstance(paper, dict):
        nested = extract_first_available(
            paper,
            ["url", "paperUrl", "arxivUrl", "arxiv_link", "pdfUrl", "pdf"],
        )
        if isinstance(nested, str) and nested.strip():
            return nested.strip()
    return ""


def paper_from_payload(paper_id: str, payload: dict[str, Any]) -> Paper:
    title = normalize_text(extract_first_available(payload, ["title", "paperTitle"])) or paper_id
    summary = normalize_text(extract_first_available(payload, ["summary", "abstract", "description"]))
    authors = ensure_list_of_strings(extract_first_available(payload, ["authors", "authorNames"]))
    published_at = parse_date(normalize_text(extract_first_available(payload, ["publishedAt", "date", "createdAt"])))
    link = resolve_paper_link(payload)
    source_link = f"https://huggingface.co/papers/{paper_id}"
    upvotes_raw = extract_first_available(payload, ["upvotes", "likes", "score"])
    try:
        upvotes = int(upvotes_raw or 0)
    except (TypeError, ValueError):
        upvotes = 0
    return Paper(
        paper_id=paper_id,
        title=title,
        upvotes=upvotes,
        summary=summary or "摘要缺失，建议打开原文确认具体方法和实验设定。",
        authors=authors,
        published_at=published_at,
        paper_link=link or source_link,
        source_link=source_link,
    )


def score_interest_matches(text: str, interest_keywords: list[str]) -> tuple[int, list[str]]:
    lowered_terms = []
    score = 0
    for keyword in interest_keywords:
        normalized = keyword.strip().lower()
        if normalized and normalized in text:
            score += 2
            lowered_terms.append(keyword)
    return score, lowered_terms


def classify_paper(paper: Paper, interest_keywords: list[str]) -> None:
    text = paper.combined_text
    best_score = -1
    best_rule: CategoryRule | None = None
    best_rule_matches: list[str] = []

    for rule in CATEGORY_RULES:
        matches = [kw for kw in rule.keywords if kw in text]
        rule_score = len(matches) * 3
        if rule_score > best_score:
            best_score = rule_score
            best_rule = rule
            best_rule_matches = matches

    interest_score, interest_matches = score_interest_matches(text, interest_keywords)
    paper.matched_terms = sorted(set(best_rule_matches + [term.lower() for term in interest_matches]))
    if best_rule and best_score > 0:
        paper.section = best_rule.section
        paper.tags = best_rule.display_tags.copy()
        paper.score = paper.upvotes + best_score + interest_score + best_rule.interest_bonus
    else:
        paper.section = DEFAULT_SECTION
        paper.tags = DEFAULT_TAGS.copy()
        paper.score = paper.upvotes + max(interest_score, 1)

    for keyword in ("benchmark", "survey", "framework", "dataset"):
        if keyword in text and keyword.title() not in paper.tags:
            paper.tags.append(keyword.title())

    if not paper.matched_terms and interest_matches:
        paper.matched_terms = [term.lower() for term in interest_matches]


def format_authors(authors: list[str]) -> str:
    return ", ".join(authors[:6]) + (" 等" if len(authors) > 6 else "") if authors else "未知作者"


def first_sentence(text: str) -> str:
    cleaned = normalize_text(text)
    if not cleaned:
        return "摘要缺失，建议先看标题和原文链接判断是否值得深入。"
    parts = re.split(r"(?<=[.!?。；;])\s+", cleaned)
    return parts[0][:180] if parts else cleaned[:180]


def infer_problem(paper: Paper) -> str:
    sentence = first_sentence(paper.summary)
    if "improve" in paper.combined_text or "improves" in paper.combined_text:
        return f"重点在于提升现有方案的效果、效率或稳定性；从摘要看，它主要针对“{sentence}”这类痛点。"
    if "benchmark" in paper.combined_text or "dataset" in paper.combined_text:
        return f"重点在于建立统一评测或数据基础，帮助你判断不同方法在“{sentence}”上的真实差距。"
    return f"这篇工作主要想解决“{sentence}”背后的实际瓶颈，并给出可复现的方法路径。"


def infer_method(paper: Paper) -> str:
    summary = paper.combined_text
    if "agent" in summary:
        return "核心方法大概率围绕 Agent workflow：任务分解、工具调用、反馈迭代或记忆机制。"
    if "diffusion" in summary:
        return "核心方法大概率基于 diffusion 生成范式，通过噪声建模和逐步去噪来提升生成质量。"
    if "quant" in summary or "quantization" in summary:
        return "核心方法大概率围绕低比特表示、校准或训练后压缩，以减少推理资源消耗。"
    if "robot" in summary or "embodied" in summary or "vla" in summary:
        return "核心方法大概率把视觉感知、语言理解和动作决策接起来，形成闭环控制或策略学习。"
    if "gpu" in summary or "cuda" in summary or "kernel" in summary:
        return "核心方法更偏系统优化，通常会改算子、内存访问模式或并行调度策略。"
    return "建议先看摘要里的方法段和实验设置，重点确认它是新模型结构、训练策略，还是工程优化。"


def infer_stack(paper: Paper) -> str:
    text = paper.combined_text
    stacks = [label for key, label in STACK_HINTS.items() if key in text]
    if not stacks:
        stacks = paper.tags[:]
    return " / ".join(dict.fromkeys(stacks)) if stacks else "建议查看原文中的模型结构图、训练配置和部署环境。"


def infer_beginner_explanation(paper: Paper) -> str:
    text = paper.combined_text
    for term, explanation in TERM_EXPLANATIONS.items():
        if term in text:
            return explanation
    if paper.section == "LLM / Agents / RAG":
        return "先把它理解成“大模型能力怎么更稳定地落到真实任务里”，重点看检索、工具调用和任务分解。"
    if paper.section == "Embodied AI / Robotics / World Models":
        return "先把它理解成“模型不仅要看懂，还要会行动”，重点看感知、决策和动作之间怎么闭环。"
    if paper.section == "Vision / Multimodal / Generation":
        return "先把它理解成“模型如何同时理解图像/视频/文本并生成结果”，重点看输入模态和输出目标。"
    if paper.section == "Efficient AI / Edge / Quantization / Serving":
        return "先把它理解成“同样的模型怎样跑得更快、更省显存、更适合上线或端侧部署”。"
    if paper.section == "Hardware / Systems":
        return "先把它理解成“底层硬件和系统软件怎样把模型算得更快”，重点看带宽、并行和算子优化。"
    return "可以先从标题、摘要首段和实验表格入手，确认它解决的是能力问题、效率问题还是评测问题。"


def infer_project_relation(paper: Paper) -> str:
    if paper.section == "LLM / Agents / RAG":
        return "如果你在做 LLM 应用、Agent workflow 或知识库问答，这类论文最容易直接转成工程方案。"
    if paper.section == "Embodied AI / Robotics / World Models":
        return "如果你在关注机器人、VLA 或 world model，这类论文能帮你建立从感知到控制的系统视角。"
    if paper.section == "Vision / Multimodal / Generation":
        return "如果你在做多模态理解、图像/视频生成或视觉语言项目，这类论文能补齐建模思路和评测方式。"
    if paper.section == "Efficient AI / Edge / Quantization / Serving":
        return "如果你关心部署、推理成本和端侧落地，这类论文通常能直接指导显存、延迟和吞吐优化。"
    if paper.section == "Hardware / Systems":
        return "如果你在研究 CUDA、算子优化、GPU/NPU 调度或 AI 基础设施，这类论文的工程价值通常很高。"
    return "如果暂时没有直接项目，也适合作为选题储备，先积累问题定义和方法分类。"


def infer_reading_advice(paper: Paper) -> str:
    if paper.upvotes >= 40 or paper.score >= 60:
        return "建议先看摘要、方法图和实验主表，再决定是否精读附录。"
    if "survey" in paper.combined_text or "benchmark" in paper.combined_text:
        return "建议把它当地图册来读，先看问题划分、评测维度，再挑和你最相关的部分细读。"
    return "建议先读标题、摘要和结论，确认是否命中你的当前方向，再回头补方法细节。"


def priority_bucket(index: int) -> str:
    if index < 3:
        return "先看"
    if index < 8:
        return "可选"
    return "暂时收藏"


def build_focus_line(paper: Paper) -> str:
    summary = first_sentence(paper.summary)
    return f"- **{paper.title}**：它在尝试解决“{summary}”对应的问题；值得看是因为与 `{paper.section}` 高度相关，而且对你关注的方向有直接参考价值。"


def build_priority_section(papers: list[Paper]) -> str:
    lines = ["## 阅读优先级建议", ""]
    buckets = {"先看": [], "可选": [], "暂时收藏": []}
    for index, paper in enumerate(papers):
        buckets[priority_bucket(index)].append(paper)
    for name in ("先看", "可选", "暂时收藏"):
        lines.append(f"### {name}")
        if not buckets[name]:
            lines.append("- 暂无。")
        else:
            for paper in buckets[name]:
                lines.append(f"- {paper.title}")
        lines.append("")
    return "\n".join(lines).rstrip()


def render_paper_markdown(paper: Paper) -> str:
    tags = ", ".join(paper.tags) if paper.tags else "General ML"
    return "\n".join(
        [
            f"### {paper.title}",
            f"- Link: {paper.paper_link}",
            f"- Upvotes: {paper.upvotes}",
            f"- Date: {paper.published_at}",
            f"- Tags: {tags}",
            f"- 一句话概括：{first_sentence(paper.summary)}",
            f"- 它解决的问题：{infer_problem(paper)}",
            f"- 核心方法：{infer_method(paper)}",
            f"- 关键技术栈：{infer_stack(paper)}",
            f"- 小白理解：{infer_beginner_explanation(paper)}",
            f"- 和我当前学习/项目的关系：{infer_project_relation(paper)}",
            f"- 建议阅读方式：{infer_reading_advice(paper)}",
            f"- 作者：{format_authors(paper.authors)}",
            f"- Hugging Face 页面：{paper.source_link}",
            "",
        ]
    )


def build_report(report_date: str, papers: list[Paper]) -> str:
    lines = [f"# Daily Paper Recommendations - {report_date}", ""]

    top_papers = papers[: min(5, max(3, len(papers)))]
    lines.extend(["## 今日重点速览", ""])
    if top_papers:
        for paper in top_papers:
            lines.append(build_focus_line(paper))
    else:
        lines.append("- 今天没有成功抓取到可用论文，建议检查网络、代理和 Hugging Face API。")
    lines.append("")
    lines.append(build_priority_section(papers))
    lines.append("")
    lines.append("## 各分类论文")
    lines.append("")

    grouped: dict[str, list[Paper]] = {
        rule.section: [] for rule in CATEGORY_RULES
    }
    grouped[DEFAULT_SECTION] = []
    for paper in papers:
        grouped.setdefault(paper.section, []).append(paper)

    for section in [rule.section for rule in CATEGORY_RULES] + [DEFAULT_SECTION]:
        lines.append(f"## {section}")
        lines.append("")
        section_papers = grouped.get(section, [])
        if not section_papers:
            lines.append("- 今天这一类没有命中的论文。")
            lines.append("")
            continue
        for paper in section_papers:
            lines.append(render_paper_markdown(paper))

    return "\n".join(lines).rstrip() + "\n"


def fetch_papers(opener: urllib.request.OpenerDirector, max_count: int) -> tuple[list[Paper], list[str]]:
    warnings: list[str] = []
    html = fetch_text(opener, HF_PAPERS_URL, REQUEST_TIMEOUT)
    paper_ids = extract_paper_ids(html, max_count)
    if not paper_ids:
        raise RuntimeError("未能从 Hugging Face Papers 页面提取到任何 paper id。")

    papers: list[Paper] = []
    for paper_id in paper_ids:
        api_url = HF_API_URL.format(paper_id=paper_id)
        try:
            payload = fetch_json(opener, api_url, REQUEST_TIMEOUT)
            if not isinstance(payload, dict):
                raise ValueError("API 返回的不是对象。")
            papers.append(paper_from_payload(paper_id, payload))
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            warnings.append(f"[warn] 论文 {paper_id} 获取失败：{exc}")
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"[warn] 论文 {paper_id} 处理失败：{exc}")
    return papers, warnings


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a daily Chinese paper digest from Hugging Face Papers.")
    parser.add_argument("--config", type=Path, help="Path to config JSON. Defaults to config.json or config.example.json.")
    parser.add_argument("--count", type=int, help="Maximum number of papers to process. Defaults to config/default value.")
    parser.add_argument("--date", help="Override report date in YYYY-MM-DD format.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config = load_config(args.config)
    interest_keywords = ensure_list_of_strings(config.get("interest_keywords"))
    default_count = config.get("default_count", MAX_PAPERS)
    try:
        count = min(MAX_PAPERS, max(1, int(args.count or default_count or MAX_PAPERS)))
    except (TypeError, ValueError):
        count = MAX_PAPERS

    report_date = args.date or date.today().isoformat()
    proxy_url = os.environ.get("HF_DAILY_PAPERS_PROXY", "").strip() or None
    opener = build_opener(proxy_url)

    RECOMMENDATIONS_DIR.mkdir(parents=True, exist_ok=True)

    try:
        papers, warnings = fetch_papers(opener, count)
    except Exception as exc:  # noqa: BLE001
        eprint(f"[error] 获取论文列表失败：{exc}")
        return 1

    if not papers:
        eprint("[error] 所有论文抓取都失败了，没有可生成的日报内容。")
        for warning in warnings:
            eprint(warning)
        return 1

    for paper in papers:
        classify_paper(paper, interest_keywords)

    papers.sort(key=lambda item: (item.score, item.upvotes), reverse=True)
    report = build_report(report_date, papers)
    output_path = RECOMMENDATIONS_DIR / f"{report_date}.md"
    output_path.write_text(report, encoding="utf-8")

    print(f"[info] 已生成日报：{output_path}")
    print(f"[info] 共处理论文：{len(papers)}")
    if warnings:
        print(f"[info] 有 {len(warnings)} 篇论文抓取失败，已跳过。")
        for warning in warnings:
            eprint(warning)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
