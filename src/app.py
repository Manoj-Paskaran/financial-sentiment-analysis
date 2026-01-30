import datetime as dt
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence, cast

import feedparser
import pandas as pd
import streamlit as st
from yarl import URL

RSS_ENDPOINT = URL("https://news.google.com/rss/search")


def build_rss_url(
    company: str,
    *,
    when: str | None = None,
    after: str | None = None,
    before: str | None = None,
    hl: str = "en-US",
    gl: str = "IN",
    ceid: str = "IN:en",
) -> str:
    query_parts: list[str] = [company]
    if when:
        query_parts.append(f"when:{when}")
    if after:
        query_parts.append(f"after:{after}")
    if before:
        query_parts.append(f"before:{before}")

    query = " ".join(query_parts)
    rss_url = RSS_ENDPOINT.with_query({"q": query, "hl": hl, "gl": gl, "ceid": ceid})
    return str(rss_url)



RSS_COLUMNS = [
    "id",
    "source_name",
    "source_url",
    "published_at",
    "title",
    "link",
    "text_body",
    "query",
    "fetched_at",
]


def get_news_df(rss_url: str) -> pd.DataFrame:
    feed = feedparser.parse(rss_url)

    entries = feed.get("entries", [])
    if not entries:
        return pd.DataFrame(columns=RSS_COLUMNS)

    rows: list[dict] = []
    for entry in entries:

        published_at = pd.NaT
        published_parsed = entry.get("published_parsed") or entry.get("updated_parsed")
        if isinstance(published_parsed, time.struct_time):
            published_at = pd.Timestamp(
                datetime(
                    published_parsed.tm_year,
                    published_parsed.tm_mon,
                    published_parsed.tm_mday,
                    published_parsed.tm_hour,
                    published_parsed.tm_min,
                    published_parsed.tm_sec,
                    tzinfo=timezone.utc,
                )
            )
        elif isinstance(published_parsed, (tuple, list)) and len(published_parsed) >= 6:
            published_parsed_seq = cast(Sequence[object], published_parsed)
            year = int(str(published_parsed_seq[0]))
            month = int(str(published_parsed_seq[1]))
            day = int(str(published_parsed_seq[2]))
            hour = int(str(published_parsed_seq[3]))
            minute = int(str(published_parsed_seq[4]))
            second = int(str(published_parsed_seq[5]))
            published_at = pd.Timestamp(
                datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc)
            )
        else:
            published_text = entry.get("published") or entry.get("updated")
            if isinstance(published_text, str):
                published_at = pd.to_datetime(published_text, errors="coerce")

        source_info = entry.get("source") or {}
        source_name = source_info.get("title", pd.NA)  # type: ignore[union-attr]
        source_url = source_info.get("href", pd.NA)  # type: ignore[union-attr]

        summary = entry.get("summary")

        rows.append(
            {
                "id": entry.get("id", pd.NA),
                "source_name": source_name or pd.NA,
                "source_url": source_url or pd.NA,
                "published_at": published_at,
                "title": entry.get("title", pd.NA),
                "link": entry.get("link", pd.NA),
                "text_body": summary if summary is not None else pd.NA,
                "query": rss_url,
                "fetched_at": pd.Timestamp.now(),
            }
        )

    return pd.DataFrame.from_records(rows, columns=RSS_COLUMNS)


def load_company_names() -> list[str]:
    csv_path = Path(__file__).resolve().parents[1] / "data" / "ind_nifty50list.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"File not found: {csv_path}")

    nifty_50_list = pd.read_csv(csv_path)

    cleaned = (
        nifty_50_list["Company Name"]
        .astype("string")
        .str.replace("Ltd.", "", regex=False)
        .str.strip()
        .dropna()
    )

    return sorted(cleaned.unique().tolist())


@st.cache_data(ttl=300)
def cached_get_news_df(rss_url: str) -> pd.DataFrame:
    return get_news_df(rss_url)


def main() -> None:
    st.set_page_config(page_title="NIFTY 50 News RSS", layout="wide")
    st.title("NIFTY 50 Company News (Google News RSS)")

    try:
        company_names = load_company_names()
    except Exception:
        st.error(
            "Could not load company names (missing file or column)."
        )
        st.stop()

    selected_company = st.sidebar.selectbox(
        "Company",
        options=company_names,
        index=0,
    )

    filter_by_date = st.sidebar.checkbox("Filter by date", value=False)
    selected_date = None
    if filter_by_date:
        selected_date = st.sidebar.date_input(
            "News date",
            value=dt.date.today(),
            help="Fetch news for the selected day (uses after:/before: search operators).",
        )

    after = None
    before = None
    if selected_date is not None:
        after = selected_date.isoformat()
        before = (selected_date + dt.timedelta(days=1)).isoformat()

    rss_url = build_rss_url(selected_company, after=after, before=before)
    st.subheader(selected_company)
    st.caption(rss_url)

    df = cached_get_news_df(rss_url)
    filtered_df = df.drop(columns=["query", "fetched_at", "id"])
    
    st.dataframe(filtered_df, width='stretch', hide_index=True)


if __name__ == "__main__":
    main()


