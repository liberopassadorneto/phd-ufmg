-- Entrada de metadados do filtro de contexto: um objeto JSON por linha (JSONL).
--
-- Universo: o filtro atual. São os vídeos mantidos pelo pré-filtro de idioma
-- (KEEP), publicados a partir de 2022 (UTC) e com legenda extraída (tabela
-- extraction). Mude o WHERE para outro recorte.
--
-- Usa o snapshot de metadados mais recente de cada vídeo. O README do passo 4
-- mostra como rodar e gravar a saída em context/input/metadados.jsonl.
set search_path = phd_pipeline;

select json_build_object(
    'video_id', v.youtube_video_id,
    'title', s.title,
    'description', s.description,
    'tags', coalesce(
        (select json_agg(t.tag_text order by t.tag_text)
           from video_metadata_tag mt
           join tag t on t.id = mt.tag_id
          where mt.metadata_snapshot_id = s.id),
        '[]'::json),
    'video_format', s.video_format,
    'published_at', s.published_at,
    'duration_seconds', s.duration_seconds,
    'has_query_in_metadata', s.has_query_in_metadata
)
from video v
join lateral (
    select *
      from video_metadata_snapshot s
     where s.video_id = v.id
     order by s.observed_at desc
     limit 1
) s on true
where s.language_prefilter_decision = 'KEEP'
  and s.published_at >= timestamptz '2022-01-01 00:00:00+00'
  and exists (select 1 from extraction e where e.video_id = v.id)
order by v.youtube_video_id;
