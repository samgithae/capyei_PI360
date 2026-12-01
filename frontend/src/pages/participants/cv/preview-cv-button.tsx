import { useEffect, useState } from 'react';
import { Eye, Loader2 } from 'lucide-react';
import { ApiError, apiFile } from '@/lib/api';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';

/**
 * "Preview PDF": the exact file an employer will receive, page by page, before anyone downloads
 * it. Fetched fresh on every open, like the download, so it never shows stale data.
 */
export function PreviewCvButton({
  path,
  className,
}: {
  path: string;
  className?: string;
}) {
  const [url, setUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  // The blob URL holds the whole file in memory; release it when the dialog closes.
  useEffect(
    () => () => {
      if (url) URL.revokeObjectURL(url);
    },
    [url],
  );

  const open = async () => {
    setBusy(true);
    setError('');
    try {
      const { blob } = await apiFile(path);
      setUrl(
        URL.createObjectURL(new Blob([blob], { type: 'application/pdf' })),
      );
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not load the CV.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={className}>
      <Button
        type="button"
        variant="outline"
        onClick={() => void open()}
        disabled={busy}
      >
        {busy ? <Loader2 className="animate-spin" /> : <Eye />}
        {busy ? 'Preparing...' : 'Preview PDF'}
      </Button>
      {error && (
        <p role="alert" className="mt-1 text-sm text-destructive">
          {error}
        </p>
      )}
      <Dialog open={!!url} onOpenChange={(o) => !o && setUrl(null)}>
        <DialogContent className="flex h-[90vh] max-w-5xl flex-col gap-3 sm:max-w-5xl">
          <DialogHeader>
            <DialogTitle>CV as employers receive it</DialogTitle>
            <DialogDescription>
              The PDF made from the details saved now. Private records never
              appear on it.
            </DialogDescription>
          </DialogHeader>
          {url && (
            <iframe
              title="CV PDF preview"
              src={url}
              className="min-h-0 w-full flex-1 rounded-md border border-border bg-muted"
            />
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
