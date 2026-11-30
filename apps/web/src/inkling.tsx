import { useMutation, useQuery } from "@tanstack/react-query";
import { ImagePlus, LoaderCircle, MessageSquareText } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

import { askInkling, readInklingStatus } from "./api";

const MAX_IMAGE_BYTES = 4 * 1024 * 1024;

export function Inkling({ hidden }: { hidden: boolean }) {
  const [prompt, setPrompt] = useState("");
  const [image, setImage] = useState<File | null>(null);
  const [attachmentError, setAttachmentError] = useState("");
  const submission = useMutation({
    mutationFn: (draft: { prompt: string; image: File | null }) => askInkling(draft.prompt, draft.image),
    retry: false,
  });
  const ticket = submission.data;
  const answer = useQuery({
    queryKey: ["inkling", ticket],
    enabled: Boolean(ticket),
    queryFn: ({ signal }) => readInklingStatus(ticket ?? "", signal),
    retry: false,
    refetchInterval: (query) => query.state.data?.status === "PENDING" && !query.state.error ? 3000 : false,
  });
  const result = answer.data;
  const waiting = submission.isPending || Boolean(ticket && (!result || result.status === "PENDING"));

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (waiting || attachmentError || !prompt.trim()) return;
    submission.mutate({ prompt: prompt.trim(), image });
  }

  return (
    <main className="shell" hidden={hidden}>
      <div className="intro">
        <h1>Ask Inkling</h1>
        <p>Ask a question or attach an image for Inkling 2 Mini to describe.</p>
      </div>
      <div className="workspace inkling-workspace">
        <form className="control-panel" onSubmit={submit}>
          <div className="control-heading"><MessageSquareText size={18} /><h2>Inkling 2 Mini</h2></div>
          <div>
            <Label htmlFor="inkling-prompt">Question</Label>
            <Textarea
              id="inkling-prompt" value={prompt} onChange={(event) => setPrompt(event.target.value)}
              maxLength={4000} rows={5} required placeholder="What would you like to know?"
            />
          </div>
          <div>
            <Label htmlFor="inkling-image" className="attachment-label">
              <ImagePlus size={16} /> Image <span>Optional</span>
            </Label>
            <Input
              id="inkling-image" type="file" accept="image/jpeg,image/png,image/webp"
              aria-describedby="inkling-image-help"
              aria-invalid={Boolean(attachmentError)}
              onChange={(event) => {
                const file = event.target.files?.[0] ?? null;
                const oversized = file !== null && file.size > MAX_IMAGE_BYTES;
                setImage(oversized ? null : file);
                setAttachmentError(oversized ? "Choose an image no larger than 4 MiB." : "");
              }}
            />
            <p className="attachment-help" id="inkling-image-help">JPEG, PNG, or WebP up to 4 MiB.</p>
            {attachmentError ? <p className="field-error" role="alert">{attachmentError}</p> : null}
          </div>
          <div className="generate-action">
            <Button variant="primary" type="submit" disabled={!prompt.trim() || Boolean(attachmentError) || waiting}>
              {waiting ? <LoaderCircle size={18} className="spinner" /> : <MessageSquareText size={17} />}
              {waiting ? "Waiting for Inkling…" : "Ask Inkling"}
            </Button>
          </div>
        </form>
        <section className="preview-panel" aria-labelledby="inkling-answer">
          <div className="preview-heading"><h2 id="inkling-answer"><MessageSquareText size={17} /> Answer</h2></div>
          <div className="inkling-answer">
            {answer.isError ? <div role="alert">
              <p>{answer.error.message}</p>
              <Button className="mt-3" disabled={answer.isFetching} onClick={() => void answer.refetch()}>
                Check status
              </Button>
            </div>
              : submission.isError ? <p role="alert">{submission.error.message}</p>
              : waiting ? <p role="status">Waiting for the Inkling answer from Modal.</p>
              : result?.status === "FAILED" ? <p role="alert">{result.error}</p>
              : result?.status === "COMPLETED" ? <p aria-live="polite" className="inkling-answer-text">{result.text}</p>
              : <p>Your answer will appear here.</p>}
          </div>
        </section>
      </div>
    </main>
  );
}
