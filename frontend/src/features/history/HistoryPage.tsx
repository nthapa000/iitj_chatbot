import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router";
import { useMe } from "../account/account";
import { call } from "../api/http";
import { Feedback } from "../chat/Feedback";
import type { Message as ChatMessage } from "../chat/chatReducer";
import { Checked } from "../chat/ReplyExtras";
import { Sources } from "../chat/Sources";
import { conversationPath, fetchConversation, fetchConversations, shownDate } from "./history";

// Loading and failure, shown the same way on both pages.
function Waiting({ error }: { error: Error | null }) {
  const { t } = useTranslation();
  if (!error) return <p>{t("app.loading")}</p>;
  return (
    <p className="note note-error" role="alert">
      {error.message}
    </p>
  );
}

// The student's conversations, newest first.
export function HistoryPage() {
  const { t, i18n } = useTranslation();
  const me = useMe();
  const list = useInfiniteQuery({
    queryKey: ["conversations"],
    queryFn: ({ pageParam }) => fetchConversations(pageParam),
    initialPageParam: "",
    getNextPageParam: (page) => page.next_cursor,
    enabled: Boolean(me.data),
    staleTime: 0,
  });
  if (!me.data) return <p>{t("history.signIn")}</p>;
  if (!list.data) return <Waiting error={list.error} />;
  const items = list.data.pages.flatMap((page) => page.items);
  return (
    <div className="panel">
      <h2>{t("history.title")}</h2>
      {items.length === 0 && <p>{t("history.empty")}</p>}
      <ul className="history">
        {items.map((item) => (
          <li key={item.conversation_id}>
            <Link to={`/history/${item.conversation_id}`}>
              {item.title || t("history.untitled")}
            </Link>{" "}
            <span className="note">{shownDate(item.created_at, i18n.language)}</span>
          </li>
        ))}
      </ul>
      {list.hasNextPage && (
        <button onClick={() => void list.fetchNextPage()}>{t("history.more")}</button>
      )}
    </div>
  );
}

// Delete after a second yes: it cannot be undone.
function DeleteButton({ id, onDeleted }: { id: string; onDeleted: (id: string) => void }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queries = useQueryClient();
  const remove = useMutation({
    mutationFn: () => call("DELETE", conversationPath(id)),
    onSuccess: () => {
      queries.removeQueries({ queryKey: ["conversation", id] });
      queries.removeQueries({ queryKey: ["conversations"] });
      onDeleted(id);
      void navigate("/history");
    },
  });
  return (
    <>
      <button onClick={() => window.confirm(t("history.confirmDelete")) && remove.mutate()}>
        {t("history.delete")}
      </button>
      {remove.error && <Waiting error={remove.error} />}
    </>
  );
}

type Stored = Awaited<ReturnType<typeof fetchConversation>>["messages"][number];

// A message as the log kept it, with what was said about its numbers.
function OldMessage({ message }: { message: Stored }) {
  // A withheld answer lists its sources without having cited them.
  const cited = message.citations.filter((source) => source.cited);
  const sources = message.status === "could_not_verify" ? message.citations : cited;
  const about = {
    status: message.status as ChatMessage["status"],
    verified: message.verified ?? false,
    citations: sources,
  };
  return (
    <div className={`bubble bubble-${message.role}`}>
      {message.text}
      <Sources sources={sources} />
      {message.role === "assistant" && (
        <>
          <Checked message={about} />
          <Feedback answerId={message.message_id} />
        </>
      )}
    </div>
  );
}

// One old conversation, with its sources.
export function ConversationPage({ onDeleted }: { onDeleted: (id: string) => void }) {
  const { t } = useTranslation();
  const { id = "" } = useParams();
  const read = useQuery({
    queryKey: ["conversation", id],
    queryFn: () => fetchConversation(id),
    retry: false,
    staleTime: 0,
  });
  if (!read.data) return <Waiting error={read.error} />;
  return (
    <div className="panel">
      <p>
        <Link to="/history">{t("history.back")}</Link>
      </p>
      <div className="chat-messages">
        {read.data.messages.map((message) => (
          <OldMessage key={message.message_id} message={message} />
        ))}
      </div>
      <DeleteButton id={id} onDeleted={onDeleted} />
    </div>
  );
}
