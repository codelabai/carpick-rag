"""환경 설정. (Day006 프로젝트 구조, Day007 설정 주입)

값이 없으면 모두 모의(mock)·메모리 모드로 동작한다. 키·URL 을 넣으면 실제 서비스로 바뀐다.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default)


@dataclass(frozen=True)
class Settings:
    data_dir: Path = ROOT / "data"
    gemini_key: str = field(default_factory=lambda: _env("GEMINI_API_KEY"))
    openai_key: str = field(default_factory=lambda: _env("OPENAI_API_KEY"))
    gemini_model: str = field(default_factory=lambda: _env("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    openai_model: str = field(default_factory=lambda: _env("OPENAI_MODEL", "gpt-4o-mini"))
    redis_url: str = field(default_factory=lambda: _env("REDIS_URL"))
    # 지식 색인 저장소 (Day014 PostgreSQL + pgvector) — 비우면 data/raw 파일에서 직접 만든다
    database_url: str = field(default_factory=lambda: _env("CARPICK_DATABASE_URL") or _env("DATABASE_URL"))
    # 그래프 질의 엔진 (Day018~019 Neo4j 5) — 비우면 인메모리 실행기
    neo4j_uri: str = field(default_factory=lambda: _env("NEO4J_URI"))
    neo4j_username: str = field(default_factory=lambda: _env("NEO4J_USERNAME") or _env("NEO4J_USER"))
    neo4j_password: str = field(default_factory=lambda: _env("NEO4J_PASSWORD"))
    # 공유 AuraDB 에서 이 프로젝트 그래프를 가리는 scope (무료 인스턴스는 DB 가 하나라 프로젝트별로 나눠 쓴다)
    neo4j_scope: str = field(default_factory=lambda: _env("NEO4J_SCOPE", "carpickrag"))
    as_url: str = field(default_factory=lambda: _env("AS_URL", "http://127.0.0.1:8011"))      # 인가 서버
    resource_uri: str = field(default_factory=lambda: _env("RESOURCE_URI", "https://carpick-rag.local/api"))
    # 로그인 보호(Day010 제한 · Day016 step-up) — 연속 실패가 이만큼이면 그 아이디를 잠근다. 시연 비밀번호는 환경 변수로 바꾼다.
    login_max_fails: int = field(default_factory=lambda: int(_env("LOGIN_MAX_FAILS", "5")))
    login_lock_sec: int = field(default_factory=lambda: int(_env("LOGIN_LOCK_SEC", "300")))
    demo_password: str = field(default_factory=lambda: _env("DEMO_PASSWORD", "demo1234"))
    state_dir: Path = field(default_factory=lambda: Path(_env("STATE_DIR") or ROOT / "data" / "state"))  # 로그인 감사 기록(git 무시)
    # 토큰 버킷 (Day010): 순간 10회까지 허용, 이후 초당 0.5회씩 충전
    bucket_capacity: int = 10
    bucket_refill_per_sec: float = 0.5
    chunk_max_chars: int = 200
    top_k: int = 4
    min_evidence: float = 0.30
    cache_ttl_sec: int = 600          # 같은 질문 답변 캐시 (Day015 TTL 캐시)
    session_ttl_sec: int = 1800       # 대화 기록 보관 시간


settings = Settings()
