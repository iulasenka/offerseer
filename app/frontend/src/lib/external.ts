type Shell = { OpenURL?: (url: string) => Promise<void> };

export const GOOGLE_LINKS = {
  twoStep: "https://myaccount.google.com/signinoptions/twosv",
  appPasswords: "https://myaccount.google.com/apppasswords",
  help: "https://support.google.com/accounts/answer/185833",
};

/** Open a help page in your browser. In the app window the Go shell only opens allowed Google pages. */
export async function openExternal(url: string): Promise<void> {
  const shell = (window as unknown as { go?: { main?: { App?: Shell } } }).go?.main?.App;
  if (shell?.OpenURL) return shell.OpenURL(url);
  window.open(url, "_blank", "noopener,noreferrer");
}
