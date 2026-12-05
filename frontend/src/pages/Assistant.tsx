import { useQueryClient } from "@tanstack/react-query";
import { AlertCircle, BookOpen, ChevronDown, FileText, MessageSquarePlus, SendHorizonal, Sparkles, Trash2, Upload, Wrench } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Markdown } from "@/components/common/markdown";
import { ConfirmDialog, useDialog } from "@/components/common/confirm";
import { PageHeader } from "@/components/common/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/form";
import { Alert, EmptyState, LoadingBlock, Spinner } from "@/components/ui/states";
import { DataTable } from "@/components/ui/table";
import { Tabs } from "@/components/ui/tabs";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime, titleCase } from "@/lib/format";
import { useAction, useGet } from "@/lib/hooks";
import type { ChatMessage, Conversation, KDoc, Page, Source, ToolUse } from "@/lib/types";
import { cn } from "@/lib/utils";

interface Turn { id: string; role: "user" | "assistant"; content: string; tools: ToolUse[]; sources: Source[]; error?: boolean }
interface ChatResponse { conversation_id: string; title: string; answer: ChatMessage; tools_used: ToolUse[]; sources: Source[] }

const SUGGESTIONS = [
  "Which medicines are running low?", "Which batches expire within 30 days?", "How much inventory value do we have?", "Which products have not sold in the last 60 days?",
  "Which medicines generate the highest gross margin?", "How much money is tied up in slow-moving products?", "Recommend restocking for next week.", "Compare this month's sales with the previous month.",
  "Show pending purchase orders.", "Which branch has the highest stockout risk?",
];

/** Rebuild display turns from persisted messages (user / assistant tool-call / tool / assistant answer). */
function toTurns(messages: ChatMessage[]): Turn[] {
  const turns: Turn[] = [];
  let pending: ToolUse[] = [];
  let calls: { name: string; arguments: unknown }[] = [];
  for (const m of messages) {
    if (m.role === "user") { turns.push({ id: m.id, role: "user", content: m.content ?? "", tools: [], sources: [] }); pending = []; }
    else if (m.role === "assistant" && m.tool_calls?.length) calls = m.tool_calls;
    else if (m.role === "tool") {
      const c = calls.find((x) => x.name === m.tool_name);
      pending.push({ name: m.tool_name ?? "tool", arguments: (c?.arguments as Record<string, unknown>) ?? {}, result: m.tool_result ?? {}, is_error: !!m.tool_result?.error });
    } else if (m.role === "assistant") { turns.push({ id: m.id, role: "assistant", content: m.content ?? "", tools: pending, sources: m.sources ?? [] }); pending = []; }
  }
  return turns;
}

function ToolCard({ t }: { t: ToolUse }) {
  const args = Object.entries(t.arguments).filter(([, v]) => v !== null && v !== "");
  return (
    <details className="group rounded-lg border border-ink-200 bg-ink-50 text-xs">
      <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2">
        <Wrench className="h-3.5 w-3.5 text-ink-500" aria-hidden />
        <span className="font-medium text-ink-700">{titleCase(t.name)}</span>
        {t.is_error ? <Badge tone="danger">error</Badge> : <Badge tone="success">live data</Badge>}
        {args.length > 0 && <span className="truncate text-ink-500">{args.map(([k, v]) => `${k}=${String(v)}`).join(", ")}</span>}
        <ChevronDown className="ml-auto h-3.5 w-3.5 text-ink-400 transition-transform group-open:rotate-180" aria-hidden />
      </summary>
      <pre className="max-h-64 overflow-auto border-t border-ink-200 px-3 py-2 text-[11px] leading-snug text-ink-700">{JSON.stringify(t.result, null, 2)}</pre>
    </details>
  );
}

function Sources({ sources }: { sources: Source[] }) {
  return (
    <div className="mt-3 rounded-lg border border-sky-200 bg-sky-50 p-3">
      <p className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-sky-800"><BookOpen className="h-3.5 w-3.5" aria-hidden />Sources from your documents</p>
      <ol className="space-y-1.5">{sources.map((s) => (
        <li key={s.index} className="text-xs text-sky-900"><span className="font-semibold">[{s.index}] {s.title}</span> <span className="text-sky-700">({s.filename}{s.page ? `, p.${s.page}` : ""} · relevance {Math.round(Number(s.similarity) * 100)}%)</span>
          <p className="mt-0.5 text-sky-800/80">“{s.excerpt}{s.excerpt.length >= 280 ? "…" : ""}”</p></li>))}</ol>
    </div>
  );
}

function Chat() {
  const qc = useQueryClient();
  const [convId, setConvId] = useState<string | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastQ, setLastQ] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const del = useDialog<Conversation>();
  const convs = useGet<Conversation[]>("/ai/conversations");
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [turns, busy]);

  const open = async (id: string) => {
    setConvId(id); setError(null); setTurns([]);
    try { const d = await api.get<{ messages: ChatMessage[] }>(`/ai/conversations/${id}`); setTurns(toTurns(d.messages)); }
    catch (e) { setError((e as Error).message); }
  };
  const fresh = () => { setConvId(null); setTurns([]); setError(null); setText(""); };
  const remove = useAction((id: string) => api.del(`/ai/conversations/${id}`), { invalidate: ["/ai/conversations"], success: "Conversation deleted", onSuccess: (_, id) => { del.close(); if (id === convId) fresh(); } });

  const send = async (q: string, retry = false) => {
    const message = q.trim();
    if (!message || busy) return;
    setBusy(true); setError(null); setLastQ(message);
    if (!retry) setTurns((t) => [...t, { id: `u${Date.now()}`, role: "user", content: message, tools: [], sources: [] }]);
    setText("");
    try {
      const r = await api.post<ChatResponse>("/ai/chat", { message, conversation_id: convId });
      setConvId(r.conversation_id);
      setTurns((t) => [...t, { id: r.answer.id, role: "assistant", content: r.answer.content ?? "", tools: r.tools_used, sources: r.sources }]);
      qc.invalidateQueries({ queryKey: ["/ai/conversations"] });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally { setBusy(false); }
  };
  const submit = (e: FormEvent) => { e.preventDefault(); void send(text); };

  return (
    <div className="grid gap-4 lg:grid-cols-[16rem_1fr]">
      <Card className="h-fit lg:sticky lg:top-20">
        <div className="p-3"><Button variant="outline" className="w-full" onClick={fresh}><MessageSquarePlus className="h-4 w-4" aria-hidden />New chat</Button></div>
        <nav aria-label="Conversations" className="max-h-[50vh] overflow-y-auto border-t border-ink-100">
          {convs.isLoading ? <LoadingBlock rows={3} /> : !convs.data?.length ? <p className="p-4 text-sm text-ink-500">Your conversations will appear here.</p> : (
            <ul>{convs.data.map((c) => (
              <li key={c.id} className={cn("group flex items-center", c.id === convId && "bg-brand-50")}>
                <button className="min-w-0 flex-1 px-4 py-2.5 text-left" onClick={() => open(c.id)} aria-current={c.id === convId}><p className="truncate text-sm font-medium text-ink-800">{c.title}</p><p className="text-xs text-ink-500">{dateTime(c.updated_at)}</p></button>
                <button aria-label={`Delete conversation ${c.title}`} className="mr-2 rounded p-1.5 text-ink-400 opacity-0 hover:text-red-600 focus:opacity-100 group-hover:opacity-100" onClick={() => del.open(c)}><Trash2 className="h-4 w-4" /></button>
              </li>))}</ul>)}
        </nav>
      </Card>

      <Card className="flex min-h-[32rem] flex-col lg:h-[calc(100vh-13rem)]">
        <div className="flex-1 space-y-5 overflow-y-auto p-5" aria-live="polite">
          {!turns.length && !busy && (
            <div className="mx-auto max-w-2xl py-6 text-center">
              <span className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-brand-50 text-brand-600"><Sparkles className="h-6 w-6" aria-hidden /></span>
              <h2 className="mt-3 text-lg font-semibold">Ask about your pharmacy</h2>
              <p className="mx-auto mt-1 max-w-md text-sm text-ink-500">Answers come from your live inventory, sales and purchasing data, and from the documents you upload. I never guess numbers, and I can't give medical advice.</p>
              <div className="mt-6 grid gap-2 text-left sm:grid-cols-2">{SUGGESTIONS.map((s) => <button key={s} onClick={() => send(s)} className="rounded-lg border border-ink-200 px-3 py-2 text-sm text-ink-700 hover:border-brand-300 hover:bg-brand-50">{s}</button>)}</div>
            </div>
          )}
          {turns.map((t) => t.role === "user" ? (
            <div key={t.id} className="flex justify-end"><div className="max-w-[85%] rounded-2xl rounded-br-sm bg-brand-600 px-4 py-2.5 text-sm text-white">{t.content}</div></div>
          ) : (
            <div key={t.id} className="flex gap-3">
              <span className="mt-1 grid h-7 w-7 shrink-0 place-items-center rounded-full bg-brand-50 text-brand-600"><Sparkles className="h-4 w-4" aria-hidden /></span>
              <div className="min-w-0 max-w-[92%] flex-1">
                {t.tools.length > 0 && <div className="mb-2 space-y-1.5">{t.tools.map((tool, i) => <ToolCard key={i} t={tool} />)}</div>}
                <div className="rounded-2xl rounded-tl-sm border border-ink-200 bg-white px-4 py-3"><Markdown text={t.content} /></div>
                {t.sources.length > 0 && <Sources sources={t.sources} />}
              </div>
            </div>
          ))}
          {busy && <div className="flex items-center gap-3 text-sm text-ink-500" role="status"><Spinner className="h-4 w-4" />Looking at your data…</div>}
          {error && (
            <div role="alert" className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden /><div className="flex-1"><p>{error}</p></div>
              <Button size="sm" variant="outline" onClick={() => send(lastQ, true)}>Retry</Button>
            </div>
          )}
          <div ref={end} />
        </div>
        <form onSubmit={submit} className="border-t border-ink-100 p-3">
          <div className="flex items-end gap-2">
            <label htmlFor="chat-input" className="sr-only">Message</label>
            <textarea id="chat-input" rows={1} value={text} maxLength={4000} placeholder="Ask about stock, expiry, sales, suppliers…" disabled={busy}
              onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void send(text); } }}
              className="max-h-40 min-h-[2.5rem] flex-1 resize-none rounded-lg border border-ink-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200 disabled:bg-ink-50" />
            <Button type="submit" aria-label="Send message" disabled={busy || !text.trim()}><SendHorizonal className="h-4 w-4" /></Button>
          </div>
          <p className="mt-1.5 text-[11px] text-ink-400">Enter to send · Shift+Enter for a new line · AI can make mistakes; figures are taken from the tool results shown above each answer.</p>
        </form>
      </Card>
      <ConfirmDialog open={del.isOpen} onClose={del.close} danger confirmLabel="Delete" title="Delete conversation?" loading={remove.isPending} onConfirm={() => del.value && remove.mutate(del.value.id)}><p>“{del.value?.title}” and its messages will be permanently deleted.</p></ConfirmDialog>
    </div>
  );
}

function Documents() {
  const { isManager } = useAuth();
  const [page, setPage] = useState(1);
  const list = useGet<Page<KDoc>>("/knowledge/documents", { page, page_size: 10 });
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const upload = useAction((fd: FormData) => api.upload<KDoc>("/knowledge/documents", fd), { invalidate: ["/knowledge/documents"], success: "Document processed and indexed", onSuccess: () => { setFile(null); setTitle(""); if (input.current) input.current.value = ""; } });
  const del = useDialog<KDoc>();
  const remove = useAction((id: string) => api.del(`/knowledge/documents/${id}`), { invalidate: ["/knowledge/documents"], success: "Document deleted", onSuccess: del.close });
  const [question, setQuestion] = useState("");
  const [ans, setAns] = useState<{ answer: string; found: boolean; refused: boolean; sources: Source[]; disclaimer: string } | null>(null);
  const ask = useAction((q: string) => api.post<NonNullable<typeof ans>>("/knowledge/ask", { question: q }), { onSuccess: (r) => setAns(r) });
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div className="space-y-6">
        {isManager && (
          <Card><CardHeader title="Upload a document" description="SOPs, supplier policies, procedures. PDF, DOCX, TXT or Markdown, up to 10 MB." />
            <CardBody className="space-y-4">
              <Field label="File" required>{(p) => <input {...p} ref={input} type="file" accept=".pdf,.docx,.txt,.md" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-brand-50 file:px-3 file:py-2 file:text-sm file:font-medium file:text-brand-700 hover:file:bg-brand-100" />}</Field>
              <Field label="Title (optional)">{(p) => <Input {...p} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Defaults to the file name" />}</Field>
              <Button loading={upload.isPending} disabled={!file} onClick={() => { const fd = new FormData(); fd.append("file", file!); if (title.trim()) fd.append("title", title.trim()); upload.mutate(fd); }}><Upload className="h-4 w-4" aria-hidden />Upload and index</Button>
              {upload.isPending && <p className="text-xs text-ink-500">Extracting text and creating embeddings. This can take a little while.</p>}
            </CardBody></Card>)}
        <Card><CardHeader title="Your documents" />
          <DataTable caption="Knowledge documents" rows={list.data?.items} rowKey={(d) => d.id} loading={list.isLoading} error={list.error?.message} page={page} pageSize={10} total={list.data?.total} onPage={setPage}
            empty={{ title: "No documents yet", description: isManager ? "Upload an SOP to let the assistant answer procedure questions with sources." : "A manager can upload documents." }}
            columns={[{ header: "Document", cell: (d) => <div className="flex items-center gap-2"><FileText className="h-4 w-4 shrink-0 text-ink-400" aria-hidden /><div><p className="font-medium">{d.title}</p><p className="text-xs text-ink-500">{d.filename} · {d.chunk_count} passages</p></div></div> },
              { header: "Added", cell: (d) => dateTime(d.created_at) }, ...(isManager ? [{ header: "", align: "right" as const, cell: (d: KDoc) => <Button variant="ghost" size="sm" aria-label={`Delete ${d.title}`} onClick={() => del.open(d)}><Trash2 className="h-4 w-4 text-red-600" /></Button> }] : [])]} /></Card>
      </div>
      <Card className="h-fit"><CardHeader title="Ask your documents" description="Answers use only your uploaded documents and cite their sources." />
        <CardBody className="space-y-4">
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (question.trim().length > 1) ask.mutate(question.trim()); }}>
            <Input aria-label="Question about your documents" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="e.g. What is our procedure for expired stock returns?" />
            <Button type="submit" loading={ask.isPending} disabled={question.trim().length < 2}>Ask</Button>
          </form>
          {ans && (<div className="space-y-3">
            {ans.refused && <Alert tone="warning">This looks like a medical question. I can only help with pharmacy operations.</Alert>}
            {!ans.found && !ans.refused && <Alert tone="info">Nothing relevant was found in your documents.</Alert>}
            <div className="rounded-lg border border-ink-200 p-4"><Markdown text={ans.answer} /></div>
            {ans.sources.length > 0 && <Sources sources={ans.sources} />}
            <p className="text-xs text-ink-500">{ans.disclaimer}</p></div>)}
          {!ans && <EmptyState title="Ask a question" description="Try asking about a procedure or policy you have uploaded." />}
        </CardBody></Card>
      <ConfirmDialog open={del.isOpen} onClose={del.close} danger confirmLabel="Delete" title="Delete document?" loading={remove.isPending} onConfirm={() => del.value && remove.mutate(del.value.id)}><p>“{del.value?.title}” and its indexed passages will be removed from the assistant's knowledge.</p></ConfirmDialog>
    </div>
  );
}

export default function AssistantPage() {
  return (
    <>
      <PageHeader title="AI Assistant" description="Ask in plain English. The assistant calls secure, read-only tools on your real data. It never writes data and never gives medical advice." />
      <Tabs tabs={[{ id: "chat", label: "Chat", content: <Chat /> }, { id: "docs", label: "Knowledge documents", content: <Documents /> }]} />
    </>
  );
}
