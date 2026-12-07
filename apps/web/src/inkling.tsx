import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowUp, Feather, LoaderCircle, Paperclip, SquarePen, X } from "lucide-react";
import { Fragment, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

import { askInkling, readAttachment, readInklingStatus, type InklingExchange } from "./api";

const MAX_IMAGE_BYTES = 4 * 1024 * 1024;

interface Turn extends InklingExchange {
  ticket: string;
  filename?: string;
  truncated: boolean;
}

interface Draft {
  prompt: string;
  image: File | null;
}

function Composer({ waiting, onSend }: { waiting: boolean; onSend: (draft: Draft) => void }) {
  const [prompt, setPrompt] = useState("");
  const [image, setImage] = useState<File | null>(null);
  const [attachmentError, setAttachmentError] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (waiting || attachmentError || !prompt.trim()) return;
    onSend({ prompt: prompt.trim(), image });
  }

  return (
    <form className="chat-composer" onSubmit={submit}>
      <Label className="sr-only" htmlFor="inkling-prompt">Question</Label>
      <Textarea
        id="inkling-prompt" className="chat-input" value={prompt}
        onChange={(event) => setPrompt(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            event.currentTarget.form?.requestSubmit();
          }
        }}
        disabled={waiting} rows={2} required placeholder="Message Inkling…"
      />
      {attachmentError && <p id="inkling-image-error" className="field-error" role="alert">{attachmentError}</p>}
      <div className="chat-tools">
        <div className="chat-file">
          <input ref={fileInput} id="inkling-image" className="sr-only" type="file" disabled={waiting}
            accept="image/jpeg,image/png,image/webp" aria-label="Image Optional"
            aria-describedby={attachmentError ? "inkling-image-error" : undefined}
            onChange={(event) => {
              const file = event.target.files?.[0] ?? null;
              const oversized = file !== null && file.size > MAX_IMAGE_BYTES;
              setImage(oversized ? null : file);
              setAttachmentError(oversized ? "Choose an image no larger than 4 MiB." : "");
              if (oversized) event.target.value = "";
            }} />
          <label htmlFor="inkling-image" title="Attach a JPEG, PNG, or WebP up to 4 MiB">
            <Paperclip size={16} aria-hidden="true" /> <span>{image?.name ?? "Attach image"}</span>
          </label>
          {image && <Button variant="ghost" aria-label="Remove image" disabled={waiting} onClick={() => {
            setImage(null);
            if (fileInput.current) fileInput.current.value = "";
          }}><X size={15} /></Button>}
        </div>
        <Button className="chat-send" variant="primary" type="submit" aria-label="Send question"
          disabled={!prompt.trim() || Boolean(attachmentError) || waiting}>
          {waiting ? <LoaderCircle size={18} className="spinner" /> : <ArrowUp size={18} />}
        </Button>
      </div>
    </form>
  );
}

function Message({ speaker, children, filename }: {
  speaker: "You" | "Inkling"; children: ReactNode; filename?: string;
}) {
  return (
    <article aria-label={speaker} className={speaker === "You" ? "chat-message outgoing" : "chat-message incoming"}>
      <div className="chat-speaker">{speaker === "Inkling" && <Feather size={14} aria-hidden="true" />}{speaker}</div>
      <div className="chat-bubble">{children}
        {filename && <small className="chat-attachment"><Paperclip size={13} aria-hidden="true" />{filename}</small>}
      </div>
    </article>
  );
}

function Conversation({ onReset, hidden }: { onReset: () => void; hidden: boolean }) {
  const submission = useMutation({
    mutationFn: async ({ draft, previous }: { draft: Draft; previous: Turn[] }) => {
      const question = { prompt: draft.prompt, imageBase64: draft.image ? await readAttachment(draft.image) : null };
      const ticket = await askInkling(question, previous.map(({ prompt, imageBase64, answer }) => ({
        prompt, imageBase64, answer,
      })));
      return { ...question, ticket, filename: draft.image?.name };
    },
    retry: false,
    gcTime: 0,
  });
  const current = submission.data;
  const status = useQuery({
    queryKey: ["inkling", current?.ticket],
    enabled: Boolean(current),
    queryFn: ({ signal }) => readInklingStatus(current?.ticket ?? "", signal),
    retry: false,
    gcTime: 0,
    staleTime: Infinity,
    refetchInterval: (query) => query.state.data?.status === "PENDING" && !query.state.error ? 3000 : false,
  });
  const result = status.data;
  const history = submission.variables?.previous ?? [];
  const completed: Turn[] = current && result?.status === "COMPLETED"
    ? [...history, { ...current, answer: result.text, truncated: result.truncated }]
    : history;
  const waiting = submission.isPending || Boolean(current && (!result || result.status === "PENDING"));
  const pendingDraft = submission.variables?.draft;

  const log = useRef<HTMLDivElement>(null);
  const followLatest = useRef(true);
  useEffect(() => {
    const thread = log.current;
    if (thread && !hidden && followLatest.current) {
      const last = thread.lastElementChild;
      if (last instanceof HTMLElement) {
        thread.scrollTop = Math.min(last.offsetTop, thread.scrollHeight - thread.clientHeight);
      }
    }
  }, [hidden, completed.length, waiting, status.isError, result?.status]);

  return (
    <section className="chat-workspace" aria-labelledby="inkling-conversation">
      <header className="chat-heading">
        <h2 id="inkling-conversation">Conversation</h2>
        {submission.status !== "idle" && <Button variant="ghost" onClick={onReset}>
          <SquarePen size={15} aria-hidden="true" />New chat
        </Button>}
      </header>
      <div className="chat-log" ref={log} role="log" aria-label="Chat messages" tabIndex={0}
        onScroll={(event) => {
          const thread = event.currentTarget;
          followLatest.current = thread.scrollHeight - thread.clientHeight - thread.scrollTop < 64;
        }}>
        {completed.map((turn) => <Fragment key={turn.ticket}>
          <Message speaker="You" filename={turn.filename}>{turn.prompt}</Message>
          <Message speaker="Inkling">{turn.answer}
            {turn.truncated && <p className="chat-warning">Inkling reached its output limit. This answer is incomplete.</p>}
          </Message>
        </Fragment>)}
        {pendingDraft && result?.status !== "COMPLETED" &&
          <Message speaker="You" filename={pendingDraft.image?.name}>{pendingDraft.prompt}</Message>}
        {status.isError ? <div className="chat-warning" role="alert">
          <p>{status.error.message}</p>
          <Button disabled={status.isFetching} onClick={() => void status.refetch()}>Check status</Button>
        </div>
          : submission.isError ? <p className="chat-warning" role="alert">{submission.error.message}</p>
          : result?.status === "FAILED" ? <p className="chat-warning" role="alert">{result.error}</p>
          : waiting ? <Message speaker="Inkling"><span className="chat-pending" role="status">
            <LoaderCircle className="spinner" size={15} aria-hidden="true" /> Waiting for reply…
          </span></Message>
          : completed.length === 0 && <div className="chat-empty">
            <Feather size={30} strokeWidth={1.4} aria-hidden="true" />
            <p>Start a conversation with Inkling</p>
          </div>}
      </div>
      <Composer key={completed.length} waiting={waiting} onSend={(draft) => {
        followLatest.current = true;
        submission.mutate({ draft, previous: completed });
      }} />
    </section>
  );
}

export function Inkling({ hidden }: { hidden: boolean }) {
  const [chat, setChat] = useState(0);
  return (
    <div id="chat-workspace" hidden={hidden}>
      <Conversation hidden={hidden} key={chat} onReset={() => setChat((value) => value + 1)} />
    </div>
  );
}
