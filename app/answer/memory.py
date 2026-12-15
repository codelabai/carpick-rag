"""대화 상태와 TTL 캐시. (Day015 Redis — 대화 세션·TTL 캐시)

REDIS_URL 이 있고 연결되면 Redis 를, 아니면 같은 인터페이스의 메모리 구현을 쓴다.
- 대화 기록: 사용자별 최근 20턴, 마지막 대화 후 30분(session_ttl)이 지나면 만료
- 답변 캐시: (역할, 질문) 이 같으면 10분(cache_ttl) 동안 검색·생성을 건너뛴다.
  역할을 키에 넣는 이유: 권한이 다른 사람에게 캐시된 답이 새어 나가면 안 되기 때문이다.
"""
from __future__ import annotations

import hashlib
import json
import time

from ..config import settings
from ..domain import find_models, find_vehicles

REFERENCE_WORDS = ("그 차", "이 차", "그차", "이차", "해당 차", "해당 매물", "그 매물", "이 매물", "그거", "거기", "그럼", "그러면")
MAX_TURNS = 20


def _connect(url: str):
    if not url:
        return None
    try:
        import redis
        client = redis.Redis.from_url(url, decode_responses=True, socket_timeout=2, socket_connect_timeout=2)
        client.ping()  # 연결이 안 되면 메모리로 폴백 — URL 만 있고 Redis 가 죽어 있어도 멈추지 않는다
        return client
    except Exception:
        return None


class ConversationStore:
    def __init__(self, redis_url: str | None = None, ttl: int | None = None, clock=time.time):
        self._r = _connect(settings.redis_url if redis_url is None else redis_url)
        self._mem: dict[str, list[dict]] = {}
        self.ttl = ttl or settings.session_ttl_sec
        self.clock = clock

    @property
    def backend(self) -> str:
        return "redis" if self._r else "memory"

    def add(self, user: str, turn: dict) -> None:
        turn = {**turn, "ts": self.clock()}
        if self._r:
            key = f"carpickrag:hist:{user}"
            self._r.rpush(key, json.dumps(turn, ensure_ascii=False))
            self._r.ltrim(key, -MAX_TURNS, -1)
            self._r.expire(key, self.ttl)
            return
        turns = [t for t in self._mem.get(user, []) if self.clock() - t["ts"] < self.ttl]
        self._mem[user] = (turns + [turn])[-MAX_TURNS:]

    def get(self, user: str) -> list[dict]:
        if self._r:
            return [json.loads(x) for x in self._r.lrange(f"carpickrag:hist:{user}", 0, -1)]
        turns = self._mem.get(user, [])
        if turns and self.clock() - turns[-1]["ts"] >= self.ttl:  # 세션 만료
            self._mem.pop(user, None)
            return []
        return list(turns)

    def clear(self, user: str) -> None:
        if self._r:
            self._r.delete(f"carpickrag:hist:{user}")
        self._mem.pop(user, None)

    def all_activity(self) -> list[dict]:
        """품질감사용: 사용자별 대화 활동 요약 (audit:read scope 가 있어야 호출된다)."""
        if self._r:
            data = {k.rsplit(":", 1)[-1]: [json.loads(x) for x in self._r.lrange(k, 0, -1)]
                    for k in self._r.scan_iter("carpickrag:hist:*")}
        else:
            data = self._mem
        return [{"user": u, "turns": len(ts), "refused": sum(t.get("refused", False) for t in ts),
                 "recent_questions": [t["question"] for t in ts[-5:]], "last_active": max(t["ts"] for t in ts)}
                for u, ts in sorted(data.items()) if ts]


class AnswerCache:
    def __init__(self, redis_url: str | None = None, ttl: int | None = None, clock=time.time):
        self._r = _connect(settings.redis_url if redis_url is None else redis_url)
        self._mem: dict[str, tuple[float, dict]] = {}
        self.ttl = ttl or settings.cache_ttl_sec
        self.clock = clock
        self.hits = self.misses = 0

    @staticmethod
    def key(role: str, question: str) -> str:
        norm = " ".join(question.split()).lower()
        return "carpickrag:ans:" + hashlib.sha256(f"{role}|{norm}".encode()).hexdigest()[:24]

    def get(self, role: str, question: str) -> dict | None:
        k = self.key(role, question)
        if self._r:
            raw = self._r.get(k)
            val = json.loads(raw) if raw else None
        else:
            item = self._mem.get(k)
            val = item[1] if item and self.clock() - item[0] < self.ttl else None
        self.hits += val is not None
        self.misses += val is None
        return val

    def put(self, role: str, question: str, value: dict) -> None:
        k = self.key(role, question)
        if self._r:
            self._r.setex(k, self.ttl, json.dumps(value, ensure_ascii=False))
        else:
            self._mem[k] = (self.clock(), value)

    def stats(self) -> dict:
        total = self.hits + self.misses
        return {"hits": self.hits, "misses": self.misses, "hit_rate": round(self.hits / total, 3) if total else 0.0}


def rewrite_query(question: str, history: list[dict]) -> str:
    """'그 차 리콜은?' 처럼 앞 대화를 가리키는 질문에 직전 매물ID(없으면 차종)를 채운다."""
    if find_vehicles(question) or find_models(question):
        return question
    if not any(w in question for w in REFERENCE_WORDS):
        return question
    ref = next(w for w in REFERENCE_WORDS if w in question)
    for turn in reversed(history):
        text = turn.get("rewritten") or turn.get("question", "")
        target = (find_vehicles(text) or find_models(text) or [None])[0]
        if target:
            if ref in ("그럼", "그러면", "거기", "그거"):
                return f"{target} {question}"
            return question.replace(ref, target, 1)  # '그 차 리콜은?' → 'CP-1003 리콜은?'
    return question
