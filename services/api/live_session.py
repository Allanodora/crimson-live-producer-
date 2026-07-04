from __future__ import annotations

import json
import os
import threading
from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass, field
from time import perf_counter
from typing import TYPE_CHECKING, Any, Callable

from services.api.timeline_store import TimelineStore

if TYPE_CHECKING:
    from packages.visual_director.live import FastVisualDirector


def _ordered_cache_set(cache: OrderedDict[str, Any], key: str, value: Any, limit: int) -> None:
    cache[key] = value
    cache.move_to_end(key)
    while len(cache) > limit:
        cache.popitem(last=False)


@dataclass
class PerformanceMetrics:
    last_input_latency_ms: float = 0.0
    last_transcription_latency_ms: float = 0.0
    last_visual_director_latency_ms: float = 0.0
    last_overlay_update_latency_ms: float = 0.0
    last_timeline_write_latency_ms: float = 0.0
    last_total_latency_ms: float = 0.0
    last_cache_hit: bool = False
    last_query_cache_hit: bool = False
    last_step_timings_ms: dict[str, float] = field(default_factory=dict)
    last_pipeline_phases_ms: dict[str, float] = field(default_factory=dict)
    decision_cache_hits: int = 0
    decision_cache_misses: int = 0
    query_cache_hits: int = 0
    query_cache_misses: int = 0
    last_updated_overlay_version: int = 0
    strict_source_mode: bool = True
    last_failed_source_attempt: dict[str, Any] = field(default_factory=dict)
    last_blocked_reason: str = ""


class LiveSession:
    def __init__(
        self,
        timeline_store: TimelineStore,
        processor: "FastVisualDirector" | None = None,
        clock: Callable[[], float] = perf_counter,
        decision_cache_size: int = 128,
        query_cache_size: int = 256,
    ) -> None:
        self.timeline_store = timeline_store
        self.processor = processor
        self.clock = clock
        self.decision_cache_size = decision_cache_size
        self.query_cache_size = query_cache_size
        self.decision_cache: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self.query_cache: OrderedDict[str, list[str]] = OrderedDict()
        self.metrics = PerformanceMetrics()
        self.overlay_version = 0
        self._lock = threading.Lock()

    def process_text(
        self,
        text: str,
        auto_overlay_enabled: bool = True,
        transcription_latency_ms: float = 0.0,
    ) -> dict[str, Any]:
        total_started = self.clock()
        if self.processor is None:
            from packages.visual_director.live import FastVisualDirector

            self.processor = FastVisualDirector()
        normalized = self.processor.cache_key(text) if hasattr(self.processor, "cache_key") else self._normalize_text(text)

        visual_started = self.clock()
        with self._lock:
            cached_result = self.decision_cache.get(normalized) if normalized is not None else None
            query_cache_snapshot = dict(self.query_cache)
        if cached_result is not None:
            result = self.processor.clone_cached_result(cached_result, text)
            decision_cache_hit = True
            query_cache_hit = True
            visual_timing_ms = (self.clock() - visual_started) * 1000
            step_timings = {"decision_cache_ms": visual_timing_ms}
            with self._lock:
                self.metrics.decision_cache_hits += 1
                self.metrics.query_cache_hits += 1
        else:
            processed = self.processor.process(text, query_cache=query_cache_snapshot, clock=self.clock)
            result = processed["result"]
            decision_cache_hit = False
            query_cache_hit = bool(processed["query_cache_hit"])
            visual_timing_ms = (self.clock() - visual_started) * 1000
            step_timings = dict(processed["timings"])
            with self._lock:
                if normalized is not None and not processed.get("skip_cache_write"):
                    _ordered_cache_set(self.decision_cache, normalized, deepcopy(result), self.decision_cache_size)
                if processed.get("query_key"):
                    _ordered_cache_set(
                        self.query_cache,
                        processed["query_key"],
                        list(result["visual_queries"]),
                        self.query_cache_size,
                    )
                self.metrics.decision_cache_misses += 1
                if query_cache_hit:
                    self.metrics.query_cache_hits += 1
                else:
                    self.metrics.query_cache_misses += 1

        overlay_started = self.clock()
        overlay_version = self.overlay_version
        strict_notice = deepcopy(result.get("strict_source_notice", {}))
        overlay_blocked = bool(result.get("skip_overlay_update", False))
        if auto_overlay_enabled and not overlay_blocked:
            overlay_version = self._save_overlay(result["overlay_payload"])
        overlay_latency_ms = (self.clock() - overlay_started) * 1000

        timeline_started = self.clock()
        self.timeline_store.append(result["timeline_entry"])
        timeline_latency_ms = (self.clock() - timeline_started) * 1000

        total_latency_ms = (self.clock() - total_started) * 1000

        result["overlay_payload"]["overlay_version"] = overlay_version
        result["timeline_entry"]["overlay_version"] = overlay_version
        result["auto_overlay_enabled"] = auto_overlay_enabled
        result["performance"] = {
            "input_latency_ms": total_latency_ms,
            "transcription_latency_ms": transcription_latency_ms,
            "visual_director_latency_ms": visual_timing_ms,
            "overlay_update_latency_ms": overlay_latency_ms,
            "timeline_write_latency_ms": timeline_latency_ms,
            "decision_cache_hit": decision_cache_hit,
            "query_cache_hit": query_cache_hit,
            "step_timings_ms": step_timings,
            "pipeline_phases_ms": self._pipeline_phases(step_timings, overlay_latency_ms, timeline_latency_ms),
            "source_strict_mode": self._strict_source_mode_enabled(),
            "source_blocked": overlay_blocked,
            "blocked_reason": strict_notice.get("reason", ""),
        }

        self._record_metrics(
            total_latency_ms=total_latency_ms,
            transcription_latency_ms=transcription_latency_ms,
            visual_timing_ms=visual_timing_ms,
            overlay_latency_ms=overlay_latency_ms,
            timeline_latency_ms=timeline_latency_ms,
            decision_cache_hit=decision_cache_hit,
            query_cache_hit=query_cache_hit,
            step_timings=step_timings,
            overlay_version=overlay_version,
            strict_notice=strict_notice,
        )
        self._log_timing(text, result["performance"])
        return result

    def performance_snapshot(self) -> dict[str, Any]:
        with self._lock:
            metrics = deepcopy(self.metrics)
            decision_cache_size = len(self.decision_cache)
            query_cache_size = len(self.query_cache)
            overlay = self.timeline_store.load_current_overlay()
        return {
            "ok": True,
            "last_input_latency_ms": metrics.last_input_latency_ms,
            "last_transcription_latency_ms": metrics.last_transcription_latency_ms,
            "last_visual_director_latency_ms": metrics.last_visual_director_latency_ms,
            "last_overlay_update_latency_ms": metrics.last_overlay_update_latency_ms,
            "last_timeline_write_latency_ms": metrics.last_timeline_write_latency_ms,
            "last_total_latency_ms": metrics.last_total_latency_ms,
            "cache": {
                "decision_hits": metrics.decision_cache_hits,
                "decision_misses": metrics.decision_cache_misses,
                "query_hits": metrics.query_cache_hits,
                "query_misses": metrics.query_cache_misses,
                "last_decision_cache_hit": metrics.last_cache_hit,
                "last_query_cache_hit": metrics.last_query_cache_hit,
                "decision_cache_size": decision_cache_size,
                "query_cache_size": query_cache_size,
            },
            "last_step_timings_ms": metrics.last_step_timings_ms,
            "last_pipeline_phases_ms": metrics.last_pipeline_phases_ms,
            "overlay_version": metrics.last_updated_overlay_version,
            "current_overlay_headline": overlay.get("headline", ""),
            "source_strict_mode": metrics.strict_source_mode,
            "last_failed_source_attempt": deepcopy(metrics.last_failed_source_attempt),
            "last_blocked_reason": metrics.last_blocked_reason,
        }

    def reset(self) -> None:
        self.timeline_store.reset()
        try:
            from packages.data_resolver.resolver import get_data_resolver

            resolver = get_data_resolver()
            resolver.cache._store.clear()
            resolver.providers._providers.clear()
        except Exception:
            pass
        with self._lock:
            self.decision_cache.clear()
            self.query_cache.clear()
            self.overlay_version = 0
            self.metrics = PerformanceMetrics()

    def clear_overlay(self) -> None:
        self.timeline_store.clear_current_overlay()

    def _save_overlay(self, payload: dict[str, Any]) -> int:
        with self._lock:
            self.overlay_version += 1
            overlay_version = self.overlay_version
        overlay_payload = deepcopy(payload)
        overlay_payload["overlay_version"] = overlay_version
        self.timeline_store.save_current_overlay(overlay_payload)
        return overlay_version

    def _record_metrics(
        self,
        total_latency_ms: float,
        transcription_latency_ms: float,
        visual_timing_ms: float,
        overlay_latency_ms: float,
        timeline_latency_ms: float,
        decision_cache_hit: bool,
        query_cache_hit: bool,
        step_timings: dict[str, float],
        overlay_version: int,
        strict_notice: dict[str, Any],
    ) -> None:
        with self._lock:
            self.metrics.last_input_latency_ms = total_latency_ms
            self.metrics.last_transcription_latency_ms = transcription_latency_ms
            self.metrics.last_visual_director_latency_ms = visual_timing_ms
            self.metrics.last_overlay_update_latency_ms = overlay_latency_ms
            self.metrics.last_timeline_write_latency_ms = timeline_latency_ms
            self.metrics.last_total_latency_ms = total_latency_ms
            self.metrics.last_cache_hit = decision_cache_hit
            self.metrics.last_query_cache_hit = query_cache_hit
            self.metrics.last_step_timings_ms = step_timings
            self.metrics.last_pipeline_phases_ms = self._pipeline_phases(
                step_timings,
                overlay_latency_ms,
                timeline_latency_ms,
            )
            self.metrics.last_updated_overlay_version = overlay_version
            self.metrics.strict_source_mode = self._strict_source_mode_enabled()
            self.metrics.last_failed_source_attempt = deepcopy(strict_notice)
            self.metrics.last_blocked_reason = str(strict_notice.get("reason", "") or "")

    def _log_timing(self, text: str, performance: dict[str, Any]) -> None:
        payload = {
            "event": "live_pipeline_timing",
            "text": text,
            **performance,
        }
        print(json.dumps(payload, ensure_ascii=False))

    def _strict_source_mode_enabled(self) -> bool:
        value = (os.getenv("STRICT_SOURCE_MODE", "false") or "false").strip().lower()
        return value not in {"0", "false", "off", "no"}

    def _normalize_text(self, text: str) -> str:
        return " ".join(text.lower().strip().split())

    def _pipeline_phases(
        self,
        step_timings: dict[str, float],
        overlay_latency_ms: float,
        timeline_latency_ms: float,
    ) -> dict[str, float]:
        if "decision_cache_ms" in step_timings:
            return {
                "speech_to_planner_ms": 0.0,
                "planner_to_producer_ms": 0.0,
                "producer_to_overlay_ms": round(step_timings.get("decision_cache_ms", 0.0) + overlay_latency_ms + timeline_latency_ms, 3),
                "overlay_render_ms": 0.0,
            }
        return {
            "speech_to_planner_ms": round(
                step_timings.get("entity_resolve_ms", 0.0)
                + step_timings.get("producer_conversation_ms", 0.0)
                + step_timings.get("input_item_ms", 0.0)
                + step_timings.get("record_ms", 0.0)
                + step_timings.get("planner_ms", 0.0),
                3,
            ),
            "planner_to_producer_ms": round(
                step_timings.get("data_resolver_ms", 0.0)
                + step_timings.get("live_match_ms", 0.0)
                + step_timings.get("producer_decision_ms", 0.0),
                3,
            ),
            "producer_to_overlay_ms": round(
                step_timings.get("asset_pipeline_ms", 0.0)
                + step_timings.get("intent_ms", 0.0)
                + step_timings.get("queries_ms", 0.0)
                + step_timings.get("placeholder_ms", 0.0)
                + overlay_latency_ms
                + timeline_latency_ms,
                3,
            ),
            "overlay_render_ms": 0.0,
        }
