import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { z } from "zod";
import { getJson } from "../api/http";

const suggestionsSchema = z.object({ questions: z.array(z.string()) });

// Shown before the first question: a line about the bot and the questions of the season.
export function EmptyState({ onAsk }: { onAsk: (question: string) => void }) {
  const { t, i18n } = useTranslation();
  const suggestions = useQuery({
    queryKey: ["suggestions", i18n.language],
    queryFn: () => getJson(`/v1/suggestions?lang=${i18n.language}`, suggestionsSchema),
    retry: false, // they are a help, not a need
  });
  return (
    <div className="chat-empty">
      <p>{t("chat.empty")}</p>
      <div className="options">
        {suggestions.data?.questions.map((question) => (
          <button key={question} onClick={() => onAsk(question)}>
            {question}
          </button>
        ))}
      </div>
    </div>
  );
}
