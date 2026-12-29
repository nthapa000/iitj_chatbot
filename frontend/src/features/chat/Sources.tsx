import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { z } from "zod";
import { Failure } from "../api/Failure";
import { ApiError, getJson } from "../api/http";
import type { ShownSource } from "./events";
import { openAt } from "./sourceLink";

// GET /v1/sources/{chunk_id} (DESIGN section 8.1).
const sourceSchema = z.object({
  title: z.string(),
  section: z.string().nullable(),
  page: z.number(),
  official_url: z.string(),
  text: z.string(),
});

// The cited passage as the index holds it, with its page.
function Passage({ chunkId }: { chunkId: string }) {
  const { t } = useTranslation();
  const source = useQuery({
    queryKey: ["source", chunkId],
    queryFn: () => getJson(`/v1/sources/${encodeURIComponent(chunkId)}`, sourceSchema),
    retry: false,
  });
  if (source.isPending) return <p className="note">{t("app.loading")}</p>;
  if (source.isError) {
    const gone = source.error instanceof ApiError && source.error.status === 404;
    if (gone) return <p className="note">{t("chat.sourceGone")}</p>;
    return <Failure error={source.error} onRetry={() => void source.refetch()} />;
  }
  const { title, section, page, official_url, text } = source.data;
  return (
    <div className="passage">
      <p className="note">
        {title}, {t("chat.page", { page })}
        {section ? `, ${section}` : ""}
      </p>
      <blockquote>{text}</blockquote>
      <a href={openAt(official_url, page, text)} target="_blank" rel="noreferrer">
        {t("chat.openOfficial")}
      </a>
    </div>
  );
}

// One source, numbered as the answer cites it; its passage opens on request.
function Source({ source }: { source: ShownSource }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const title = source.title ?? t("chat.source", { n: source.n });
  return (
    <li>
      [{source.n}]{" "}
      {source.official_url ? (
        <a href={openAt(source.official_url, source.page ?? 1)} target="_blank" rel="noreferrer">
          {title}
        </a>
      ) : (
        title
      )}
      {source.page ? `, ${t("chat.page", { page: source.page })}` : ""}{" "}
      <button className="link" onClick={() => setOpen(!open)} aria-expanded={open}>
        {open ? t("chat.hidePassage") : t("chat.showPassage")}
      </button>
      {open && <Passage chunkId={source.chunk_id} />}
    </li>
  );
}

// The documents an answer comes from.
export function Sources({ sources }: { sources: ShownSource[] }) {
  const { t } = useTranslation();
  if (sources.length === 0) return null;
  return (
    <ul className="sources" aria-label={t("chat.sources")}>
      {sources.map((source) => (
        <Source key={source.n} source={source} />
      ))}
    </ul>
  );
}
