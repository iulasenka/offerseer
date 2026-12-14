type Shell = { SaveTextFile?: (name: string, content: string) => Promise<string> };

/**
 * Save text to a file the user picks. In the app window the Go shell shows a native "Save as" dialog
 * (returns the path, or "" if cancelled). In a browser it falls back to a download.
 */
export async function saveTextFile(name: string, content: string, mime = "text/csv"): Promise<string | null> {
  const shell = (window as unknown as { go?: { main?: { App?: Shell } } }).go?.main?.App;
  if (shell?.SaveTextFile) {
    const path = await shell.SaveTextFile(name, content);
    return path || null;
  }
  const url = URL.createObjectURL(new Blob([content], { type: mime }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
  return name;
}
