// Side panel with the "add application" form. Saved jobs replace the WhatsApp link list.
import { useEffect, useState, type FormEvent } from "react";
import { api, type Application, type NewApplication, type Platform } from "../api";

const input =
  "w-full rounded-sm border border-border-strong bg-surface px-3 py-2 text-sm placeholder:text-ink-muted";

export function AddApplicationSheet(props: {
  onClose: () => void;
  onCreated: (app: Application) => void;
}) {
  const { onClose, onCreated } = props;
  const [form, setForm] = useState<NewApplication>({
    company: "",
    role: "",
    platform: "linkedin",
    status: "saved",
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Escape closes the panel, like any dialog.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const set = <K extends keyof NewApplication>(key: K, value: NewApplication[K]) =>
    setForm((f) => ({ ...f, [key]: value }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      // Send empty optional fields as null rather than "".
      const clean = Object.fromEntries(
        Object.entries(form).map(([k, v]) => [k, v === "" ? null : v]),
      ) as NewApplication;
      onCreated(await api.create(clean));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-20 flex justify-end bg-ink/20" onClick={onClose}>
      <form
        role="dialog"
        aria-label="Add application"
        onSubmit={submit}
        onClick={(e) => e.stopPropagation()}
        className="flex h-full w-full max-w-md flex-col gap-4 overflow-y-auto border-l border-border bg-surface p-6 shadow-xl"
      >
        <h2 className="font-display text-2xl">Add application</h2>

        <label className="text-sm">
          Company
          <input required autoFocus className={input} value={form.company}
            onChange={(e) => set("company", e.target.value)} />
        </label>
        <label className="text-sm">
          Role
          <input required className={input} value={form.role}
            onChange={(e) => set("role", e.target.value)} />
        </label>
        <label className="text-sm">
          Platform
          <select className={input} value={form.platform}
            onChange={(e) => set("platform", e.target.value as Platform)}>
            <option value="linkedin">LinkedIn</option>
            <option value="naukri">Naukri</option>
            <option value="other">Other</option>
          </select>
        </label>
        <label className="text-sm">
          Job link
          <input type="url" className={input} placeholder="https://…" value={form.job_url ?? ""}
            onChange={(e) => set("job_url", e.target.value)} />
        </label>

        <fieldset className="text-sm">
          <legend className="mb-1">Where are you with it?</legend>
          {(["saved", "applied"] as const).map((s) => (
            <label key={s} className="mr-4 inline-flex items-center gap-2">
              <input type="radio" name="status" checked={form.status === s}
                onChange={() => set("status", s)} />
              {s === "saved" ? "Saved, not applied yet" : "Already applied"}
            </label>
          ))}
        </fieldset>

        {form.status === "saved" && (
          <label className="text-sm">
            Why not yet? <span className="text-ink-muted">(optional)</span>
            <input className={input} placeholder="Need a referral, resume not ready…"
              value={form.not_applied_reason ?? ""}
              onChange={(e) => set("not_applied_reason", e.target.value)} />
          </label>
        )}
        <label className="text-sm">
          Notes <span className="text-ink-muted">(optional)</span>
          <textarea rows={3} className={input} value={form.notes ?? ""}
            onChange={(e) => set("notes", e.target.value)} />
        </label>

        {error && <p role="alert" className="text-sm text-[var(--status-rejected-ink)]">{error}</p>}

        <div className="mt-auto flex justify-end gap-2">
          <button type="button" onClick={onClose}
            className="rounded-sm px-4 py-2 text-sm hover:bg-surface-2">
            Cancel
          </button>
          <button disabled={saving}
            className="rounded-sm bg-accent px-4 py-2 text-sm font-medium text-accent-ink hover:bg-accent-hover disabled:opacity-60">
            {saving ? "Saving…" : "Save"}
          </button>
        </div>
      </form>
    </div>
  );
}
