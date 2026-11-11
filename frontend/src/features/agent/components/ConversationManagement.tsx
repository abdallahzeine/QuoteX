import { useState } from "react";
import type { Conversation } from "../api";
import { ConfirmDialog } from "../../../components/ui/ConfirmDialog";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
export default function ConversationManagement({
  conversation,
  busy,
  active,
  error,
  onPatch,
  onDelete
}: {
  conversation: Conversation;
  busy: boolean;
  active: boolean;
  error: string;
  onPatch: (data: Record<string, unknown>) => Promise<boolean | undefined>;
  onDelete: () => Promise<boolean | undefined>;
}) {
  const [remove, setRemove] = useState(false),
    [rename, setRename] = useState(false),
    [title, setTitle] = useState("");
  return <>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="outline" size="sm" disabled={busy} onClick={() => {
        setTitle(conversation.title);
        setRename(true);
      }}>
          Rename conversation
        </Button>
        <Button variant="outline" size="sm" disabled={busy} onClick={() => void onPatch({
        archived: !conversation.archived
      })}>
          {conversation.archived ? "Unarchive" : "Archive"} conversation
        </Button>
        <Button variant="outline" size="sm" disabled={busy || active} onClick={() => setRemove(true)}>
          Delete conversation
        </Button>
      </div>

      {rename && <form className="flex basis-full flex-wrap items-end gap-2" onSubmit={e => {
      e.preventDefault();
      void onPatch({
        title: title.trim()
      }).then(saved => {
        if (saved) setRename(false);
      });
    }}>
          <label className="flex min-w-48 flex-1 flex-col gap-1.5 text-sm">
            Conversation title
            <Input autoFocus value={title} onChange={e => setTitle(e.target.value)} />
          </label>
          <Button disabled={busy || !title.trim()}>
            Save
          </Button>
          <Button type="button" variant="outline" onClick={() => setRename(false)}>
            Cancel
          </Button>
        </form>}
      <ConfirmDialog open={remove} error={remove ? error : null} title="Delete conversation?" busy={busy} onCancel={() => setRemove(false)} onConfirm={() => void onDelete().then(saved => {
      if (saved) setRemove(false);
    })}>
        This permanently deletes the conversation and its recorded history.
      </ConfirmDialog>
</>;
}
