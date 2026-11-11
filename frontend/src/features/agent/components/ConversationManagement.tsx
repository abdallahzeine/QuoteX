import { useState } from "react";
import type { Conversation } from "../api";
import { ConfirmDialog } from "../../../components/ui/ConfirmDialog";
import { inputClass } from "../../../components/ui/classes";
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
  return <>          {conversation && <div className="agent-actions">
              <button className="btn btn-sm" disabled={busy} onClick={() => {
        setTitle(conversation.title);
        setRename(true);
      }}>
                Rename conversation
              </button>
              <button className="btn btn-sm" disabled={busy} onClick={() => void onPatch({
        archived: !conversation.archived
      })}>
                {conversation.archived ? "Unarchive" : "Archive"} conversation
              </button>
              <button className="btn btn-sm" disabled={busy || active} onClick={() => setRemove(true)}>
                Delete conversation
              </button>
            </div>}

        {rename && <form className="agent-inline" onSubmit={e => {
      e.preventDefault();
      void onPatch({
        title: title.trim()
      }).then(saved => {
        if (saved) setRename(false);
      });
    }}>
            <label>
              Conversation title
              <input autoFocus className={inputClass} value={title} onChange={e => setTitle(e.target.value)} />
            </label>
            <button className="btn" disabled={busy || !title.trim()}>
              Save
            </button>
            <button type="button" className="btn" onClick={() => setRename(false)}>
              Cancel
            </button>
          </form>}
      <ConfirmDialog open={remove} error={remove ? error : null} title="Delete conversation?" busy={busy} onCancel={() => setRemove(false)} onConfirm={() => void onDelete().then(saved => {
      if (saved) setRemove(false);
    })}>
        This permanently deletes the conversation and its recorded history.
      </ConfirmDialog>
</>;
}
