from __future__ import annotations

from datetime import datetime, timezone


class TrendStageTrendsProvider:
    def fetch_trending(self) -> list[dict]:
        try:
            from pytrends.request import TrendReq
        except ImportError:
            return []

        try:
            pytrends = TrendReq(hl="en-US", tz=0)
            trending = pytrends.trending_searches(pn="united_states")
        except Exception:
            return []

        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        stories: list[dict] = []
        for _, row in trending.head(20).iterrows():
            topic = row[0] if isinstance(row[0], str) else str(row[0])
            stories.append(
                {
                    "title": topic,
                    "description": f"Trending on Google: {topic}",
                    "source": "google_trends",
                    "category": "trending_general",
                    "timestamp": now,
                    "is_trending": True,
                    "has_graph": False,
                    "has_image": False,
                    "url": f"https://trends.google.com/trends/explore?q={topic}",
                }
            )
        return stories

    def fetch_related_queries(self, topic: str) -> list[str]:
        try:
            from pytrends.request import TrendReq
        except ImportError:
            return []

        try:
            pytrends = TrendReq(hl="en-US", tz=0)
            pytrends.build_payload([topic], timeframe="now 1-d")
            related = pytrends.related_queries()
        except Exception:
            return []

        queries: list[str] = []
        rising = (related.get(topic, {}) or {}).get("rising")
        if rising is None:
            return []
        for _, row in rising.head(10).iterrows():
            query = str(row.get("query", "") or "").strip()
            if query:
                queries.append(query)
        return queries
