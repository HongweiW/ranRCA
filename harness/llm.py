"""OpenAI-compatible client for the local Nemotron (vLLM). Counts tokens per call; parses one JSON object per answer.

Role in ranRCA: the only place that talks to the model. The agent's deciding call (and the board mode's test calls)
go through chat(); Usage collects tokens and every message for the eval's cost figures and the UI's message view.
"""
import json
import os
import re
import threading
import time

from openai import OpenAI

BASE_URL = os.environ.get("RANRCA_LLM_URL", "http://localhost:8000/v1")
MODEL = os.environ.get("RANRCA_LLM_MODEL", "nemotron")
_client = None
_lock = threading.Lock()


def client():
    """One shared OpenAI-compatible client for the local vLLM server (thread-safe lazy init; 10 min timeout per call).
    """
    global _client
    with _lock:
        if _client is None:
            _client = OpenAI(base_url=BASE_URL, api_key=os.environ.get("RANRCA_LLM_KEY", "none"), timeout=600)
    return _client


class Usage:
    """Token, call and time counters for one agent run, plus the full message log; thread-safe (board mode calls in
    parallel).
    """
    def __init__(self):
        self.calls = self.prompt = self.completion = 0
        self.seconds = 0.0
        self.log = []          # every call: messages sent, reply, tokens, seconds (the UI's message flow)
        self._l = threading.Lock()

    def add(self, p, c, s):
        """Count one call's prompt and completion tokens and seconds."""
        with self._l:
            self.calls += 1
            self.prompt += p
            self.completion += c
            self.seconds += s

    def to_dict(self):
        """The counters as stored in a result (eval: tokens and LLM seconds per case)."""
        return {"calls": self.calls, "prompt_tokens": self.prompt, "completion_tokens": self.completion,
                "llm_seconds": round(self.seconds, 1)}


def parse_json(content):
    """The first JSON object in a reply (fenced or bare), tolerating trailing commas; None if there is none."""
    if not content:
        return None
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", content, re.S)
    raw = m.group(1) if m else content[content.find("{"): content.rfind("}") + 1]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # tolerate trailing commas
        try:
            return json.loads(re.sub(r",\s*([}\]])", r"\1", raw))
        except json.JSONDecodeError:
            return None


def chat(messages, think=False, max_tokens=4000, temperature=0.3, usage=None, retries=2):
    """Returns (parsed JSON or None, raw content).

    think switches Nemotron's reasoning on (chat template flag). The reasoning text before </think> is dropped.
    A reply without a parsable JSON object is asked again (up to retries times), with the reply and a short
    correction appended; every attempt is logged in usage.log with whether it reasoned and whether it overran.
    """
    last = ""
    for attempt in range(retries + 1):
        t0 = time.time()
        r = client().chat.completions.create(
            model=MODEL, messages=messages, temperature=temperature, top_p=0.95, max_tokens=max_tokens,
            extra_body={"chat_template_kwargs": {"enable_thinking": think}})
        content = r.choices[0].message.content or ""
        overrun = think and r.choices[0].finish_reason == "length"
        if "</think>" in content:
            content = content.split("</think>", 1)[1]
        obj = parse_json(content)
        if usage is not None:
            usage.add(r.usage.prompt_tokens, r.usage.completion_tokens, time.time() - t0)
            with usage._l:
                usage.log.append({"t": round(t0, 2), "messages": [dict(m) for m in messages], "reply": content,
                                  "prompt_tokens": r.usage.prompt_tokens, "completion_tokens": r.usage.completion_tokens,
                                  "seconds": round(time.time() - t0, 1), "parsed": obj is not None,
                                  "think": think, "overrun": overrun})
        if obj is not None:
            return obj, content
        last = content
        # A reasoning overrun is asked again with reasoning on. Measured on net2 (2026-12-20): retrying without
        # reasoning, with a 20k cap, gave 67/84 % against 79/93 % for this; reasoning off throughout 68/86 %.
        messages = messages + [{"role": "assistant", "content": content[-2000:]},
                               {"role": "user", "content": "Your answer was not one valid JSON object. Answer again with the JSON object only."}]
    return None, last
