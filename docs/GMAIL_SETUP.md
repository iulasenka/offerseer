# Connecting Gmail

OfferSeer copies your job-related emails from Gmail to your computer, so it can track your applications without you entering every update by hand. This page explains how to prepare your Google account, how to connect, and what to do when something goes wrong.

## What OfferSeer does with Gmail

- **Reads only what matches your rules.** You choose the rules: emails from hiring systems, subject keywords, a Gmail label, or your own Gmail search. Everything else in your mailbox is never downloaded.
- **Read-only.** It never sends, deletes, moves or labels emails. It doesn't mark them as read either, because it opens your mailbox in read-only mode.
- **Keeps everything on your computer.** Imported emails are saved in your data folder (see [README](../README.md#where-your-data-lives)), and today nothing uploads them. The planned Google Drive backup (Stage 5) will include them, encrypted on your computer first.
- **Checks for new emails** when the app starts, every 15 minutes while it's open, and when you click **Check now**.

## How it signs in: app passwords

OfferSeer signs in with an **app password**. This is a separate 16-character password that Google creates just for OfferSeer.

- You never type your Google password into OfferSeer.
- The app password only gives access to email. It can't be used to sign in to your Google account or change its settings, or to reach Google Drive, which will have a separate sign-in (planned).
- You can revoke it at any time in your Google account, and OfferSeer then loses access immediately.
- OfferSeer keeps it only in your system keychain: GNOME Keyring on Linux, Windows Credential Manager on Windows. It's never written to OfferSeer's files or backups. If your computer has no secure keychain, OfferSeer won't connect.

Each device has its own app password. If you use OfferSeer on two computers, create one app password per computer (for example "OfferSeer – Workstation" and "OfferSeer – Surface"). That way, revoking one doesn't affect the other.

## Before you start: prepare your Google account

App passwords are only available when **all** of these are true:

| Requirement | How to check |
|---|---|
| **2-Step Verification is on.** | [Google security settings](https://myaccount.google.com/security) → "How you sign in to Google" → 2-Step Verification should say *On*. |
| **2-Step Verification has a second step besides passkeys or security keys**, such as Google prompts on your phone, an authenticator app, or SMS codes. | On the same page, look at the list of second steps. If it shows only passkeys or security keys, add another one. |
| **Advanced Protection is off.** | [Advanced Protection](https://landing.google.com/advancedprotection/) blocks app passwords completely. If you're enrolled, the security page says so. |
| **It's a personal account (@gmail.com), or your organisation allows app passwords.** | For work or school accounts, the admin decides. Only they can turn app passwords on. |

### Turn on 2-Step Verification

1. Open [myaccount.google.com/signinoptions/twosv](https://myaccount.google.com/signinoptions/twosv) and sign in.
2. Click **Turn on 2-Step Verification** and follow the steps. Choose a phone prompt or an authenticator app as the second step.
3. Wait a minute, then continue below.

## Create an app password

1. Open [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) and sign in.
2. In **App name**, type `OfferSeer` (or `OfferSeer – <device name>`), then click **Create**.
3. Google shows a 16-letter password in four groups, like `abcd efgh ijkl mnop`. **Copy it now**, because Google only shows it once. You can paste it with or without the spaces.
4. Close the Google window. You don't need to save the password anywhere else: OfferSeer stores it in your keychain.

## Connect OfferSeer

1. In OfferSeer, open **Connections** → **Connect Gmail**.
2. Enter your Gmail address and paste the app password, then click **Connect and test**. OfferSeer signs in once to check it works.
3. **Choose which emails to import.** The defaults are:
   - emails from hiring systems (Greenhouse, Lever, Workday, Ashby and 14 more)
   - emails whose subject mentions application, interview, offer, "unfortunately", "next steps" and similar words
   - nothing from Gmail's Promotions and Social tabs (job alerts, newsletters)
   - the last 120 days

   Optional extras:
   - **Everything with my Gmail label:** useful if you already label job emails, e.g. `JobSearch`.
   - **Advanced: edit as a Gmail search:** write any search you'd type in the Gmail search box, e.g. `after:2026/06/01 (label:jobs OR from:recruiter@agency.com)`.
4. Click **Preview** to see how many emails match and the newest ones. Adjust the rules until the sample looks right.
5. Click **Start importing**. Emails download in the background, and the Connections screen shows the progress. You can keep using the app meanwhile.

You can change the rules later in **Connections** → **Edit import rules**. Emails already imported stay, and new rules can also pick up older emails, without creating duplicates.

## Check that it worked

- In Gmail, emails that were unread before the import are **still unread**.
- On Linux, `secret-tool search service OfferSeer` shows an entry named `gmail:<your address>`. Your data folder contains no copy of the password, so `grep -r "<first 4 letters>" ~/.local/share/OfferSeer` finds nothing.

## Troubleshooting

| What you see | What it means | What to do |
|---|---|---|
| Google says **"The setting you are looking for is not available for your account"** on the app passwords page. | One of the requirements in [Before you start](#before-you-start-prepare-your-google-account) isn't met. | Turn on 2-Step Verification, add a second step besides passkeys or security keys, or check for Advanced Protection or a work account. See [If app passwords aren't available](#if-app-passwords-arent-available). |
| **"Google needs an app password here, not your normal Google password."** | You entered your regular Google password. | Create an app password and paste that instead. |
| **"Google didn't accept this address and app password."** | There's a typo, or the app password was revoked. | Check the address. Create a new app password and try again. |
| **"Couldn't reach Gmail."** | You're offline, or a firewall blocks `imap.gmail.com` port 993. | Check your connection. OfferSeer retries at the next check on its own. |
| **No secure keychain found.** | On Linux, GNOME Keyring isn't installed or isn't unlocked. | `sudo apt install gnome-keyring`, then log out and in again. You can test it in **Settings** → **Test keyring**. |
| **Red banner: "Gmail stopped syncing".** | Google rejected the app password 3 times in a row. OfferSeer stopped trying so Google doesn't lock your account. This usually happens after you change your Google password, which removes all app passwords. | Click **Fix now**, create a new app password and paste it. OfferSeer catches up on everything since the last email it saw, without duplicates. |
| **Preview shows 0 emails.** | The rules match nothing. | Widen the date range, turn on more rules, or try the same search in Gmail's search box to see what it finds. |

## Disconnecting

**Connections** → **Disconnect** removes the app password from this computer's keychain. Emails already imported stay. To remove access completely, also delete the app password at [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).

## If app passwords aren't available

If your account can't get app passwords, for example because of Advanced Protection or a work policy, OfferSeer can't connect to Gmail directly yet. Two alternatives are planned:

- **Sign in with Google (OAuth):** you create a small private Google Cloud project, and OfferSeer signs in through your browser with read-only access. Create the project in [Personal mode](https://support.google.com/cloud/answer/15549945) to avoid Google's weekly sign-in for test apps. You'd still sign in again after changing your Google password.
- **Import a Gmail export:** you download your mail from [Google Takeout](https://takeout.google.com/) as an `.mbox` file, and OfferSeer imports it. Nothing connects to Google, but new emails need a fresh export.

Until then, you can keep adding applications by hand on the **Applications** screen.
