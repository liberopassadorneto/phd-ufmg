import pandas as pd

from ytcollector.temporal.series import build_frames, general_series, month_range, query_series, to_month

MONTHS = month_range(pd.Period("2024-01", "M"), pd.Period("2024-03", "M"))
CHANNEL_MONTHS = month_range(pd.Period("2023-12", "M"), pd.Period("2024-03", "M"))


def _frames():
    videos = pd.DataFrame(
        {
            "video_id": ["v1", "v2", "v3", "v4"],
            "channel_id": ["c1", "c1", "c2", "c3"],
            "published_at": ["2024-01-10T00:00:00Z", "2024-01-31T23:59:59Z", "2024-03-01T00:00:00Z",
                             "2024-03-05T00:00:00Z"],
            "queries": [["Ozempic", "Wegovy"], ["Ozempic"], ["Wegovy"], ["Ozempic"]],
            "view_count": pd.array([100, 10, 5, None], dtype="Int64"),
            "like_count": pd.array([None, 1, 2, 3], dtype="Int64"),
            "comment_count": pd.array([1, 1, 1, 1], dtype="Int64"),
        }
    )
    context = pd.DataFrame(
        {
            "video_id": ["v1", "v1", "v2", "v3", "v4"],
            "query": ["Ozempic", "Wegovy", "Ozempic", "Wegovy", "Ozempic"],
            "context_pass": [True, False, False, True, True],
        }
    )
    channels = pd.DataFrame(
        {"channel_id": ["c1", "c2", "c3"], "published_at": ["2023-12-01T00:00:00Z", "2024-03-01T00:00:00Z", None]}
    )
    return build_frames(videos, {"v1", "v2", "v3"}, context, channels)


def _value(df, metrica, mes, **keys):
    rows = df[(df["metrica"] == metrica) & (df["mes"] == mes)]
    for key, value in keys.items():
        rows = rows[rows[key] == value]
    assert len(rows) == 1
    return rows["valor"].iloc[0]


def test_general_counts_unique_videos_and_fills_empty_months():
    general = general_series(_frames(), MONTHS, CHANNEL_MONTHS)
    assert _value(general, "videos", "2024-01", recorte="raw") == 2
    assert _value(general, "videos", "2024-02", recorte="raw") == 0
    assert _value(general, "videos", "2024-03", recorte="raw") == 2
    assert _value(general, "videos", "2024-03", recorte="lang") == 1  # v4 descartado pelo idioma
    # v2 não cita nenhuma query; v1 cita Ozempic (basta uma)
    assert _value(general, "videos", "2024-01", recorte="lang_context") == 1


def test_each_query_uses_its_own_context_result():
    per_query = query_series(_frames(), ["Ozempic", "Wegovy"], MONTHS)
    assert set(per_query["metrica"]) == {"videos"}
    assert _value(per_query, "videos", "2024-01", query="Ozempic", recorte="raw") == 2
    assert _value(per_query, "videos", "2024-01", query="Ozempic", recorte="lang_context") == 1
    assert _value(per_query, "videos", "2024-01", query="Wegovy", recorte="raw") == 1
    assert _value(per_query, "videos", "2024-01", query="Wegovy", recorte="lang_context") == 0
    assert _value(per_query, "videos", "2024-03", query="Wegovy", recorte="lang_context") == 1


def test_channels_counted_once_by_creation_month():
    general = general_series(_frames(), MONTHS, CHANNEL_MONTHS)
    assert _value(general, "canais_novos", "2023-12", recorte="raw") == 1  # c1, com 2 vídeos
    assert _value(general, "canais_novos", "2024-03", recorte="raw") == 1  # c2; c3 sem data
    assert _value(general, "canais_novos", "2024-01", recorte="raw") == 0


def test_engagement_sums_skip_missing_values():
    general = general_series(_frames(), MONTHS, CHANNEL_MONTHS)
    assert _value(general, "views", "2024-01", recorte="raw") == 110
    assert _value(general, "likes", "2024-01", recorte="raw") == 1
    assert _value(general, "views", "2024-03", recorte="raw") == 5
    assert _value(general, "comentarios", "2024-02", recorte="raw") == 0


def test_to_month_accepts_mixed_iso_formats():
    # A API devolve datas de canal com e sem fração de segundo na mesma coluna.
    months = to_month(pd.Series(["2026-01-14T01:38:23.694836Z", "2019-02-25T15:12:16Z", None, "lixo"]))
    assert list(months[:2].astype(str)) == ["2026-01", "2019-02"]
    assert months[2:].isna().all()
