# My Mail: feasibility check (step A)

> Do this before any code for phase P11 (`docs/PLAN.md`). It answers one question: **can a student connect their college mailbox to our app at all?** About 30 to 45 minutes. Use only your own mailbox. No mail is read by any program here, and Google asks for no payment card.

**Never paste into this file, a chat or Git:** the client secret, a `code=` value from the address bar, real email addresses, or any mail text.

## Part 1: make a test app
Menu names in the Google console change now and then; look for the closest match.
1. Open https://console.cloud.google.com signed in with your **college** account and try to create a project, for example `askiitj-mail-test`.
   - Works: write down whether it sits under the organisation `iitj.ac.in` or "No organisation".
   - Blocked: write that down, and create the project with a personal Google account instead.
2. In **APIs and services**, search for **Gmail API** and enable it.
3. Open **Google Auth Platform** (older name: OAuth consent screen) and fill in the app name and contact.
4. Under **Audience**, see whether **Internal** can be selected. Write down yes or no, then choose **External** and leave it in **Testing**. Do not switch on Internal for the whole institute without IT's agreement.
5. Add your college address as a **test user**.
6. Under **Data access**, add the scope `https://www.googleapis.com/auth/gmail.readonly`.
7. Under **Clients**, create a **Web application** client with the redirect address `http://localhost:8765/`. Copy the client id. You do not need the secret.

## Part 2: does IITJ allow it?
Put your client id and college address into this link (one line) and open it in a browser where you are signed in to the college account:
```
https://accounts.google.com/o/oauth2/v2/auth?client_id=CLIENT_ID&redirect_uri=http%3A%2F%2Flocalhost%3A8765%2F&response_type=code&scope=https%3A%2F%2Fwww.googleapis.com%2Fauth%2Fgmail.readonly&access_type=online&login_hint=COLLEGE_ADDRESS
```
| You see | Meaning |
|---|---|
| A warning that the app is not verified, then a consent page, then a "can't reach localhost" page whose address contains `code=` | **Allowed.** The localhost error is expected: nothing is running there |
| `admin_policy_enforced`, or "blocked by your administrator" | **Blocked by IITJ.** Only IT can allow it, by trusting our app or owning an Internal one (see the draft mail); P11 waits for them |
| `access_denied` | You pressed cancel, or you are not in the test user list |
| `redirect_uri_mismatch` | The redirect address in Part 1 step 7 has a typo |

The code in the address is useless without the secret and expires by itself. Close the tab.

## Part 3: does renewal work without asking again?
Our design keeps access for one hour only, then renews it quietly. Open the same link with `&prompt=none` added at the end.
- The address contains `code=`: **works.**
- The address contains `error=consent_required` or `error=interaction_required`: **does not work.** The student would have to click once an hour, and we rethink the design in ADR 0007.

The unverified-app warning of a test app may cause that error by itself, so an error here is a hint, not proof.

Try it again after 8 days. In Testing mode Google ends consent after 7 days, so it should then fail; that confirms the weekly reconnect for pilot testers.

## Part 4: what do official mails look like?
In Gmail, open about 10 official mails of different kinds, use the three-dot menu and **Show original**, and write down only the **pattern**:
- Office or faculty sender, for example `office.name@iitj.ac.in`.
- Student sender: a roll number, or also a form like `name.1@iitj.ac.in`? Our rule for leaving out students' mails depends on this.
- Mailing list: is `From` the person or the list? Is there a `List-ID` line?
- `Authentication-Results`: does it say `dkim=pass` and `dmarc=pass`? This is how we spot a forged sender.
- Outside senders students need, for example Google Classroom or the placement portal.

## Results
This repository is public. Fill in a private copy of this table; put only "allowed" or "blocked" into Git.

| Check | Result | Date |
|---|---|---|
| College account can create a project; under which organisation | | |
| "Internal" can be selected | | |
| Consent for `gmail.readonly` allowed for an iitj.ac.in account | | |
| Quiet renewal (`prompt=none`) works | | |
| Quiet renewal after 8 days | | |
| Student address patterns | | |
| Office and mailing list patterns | | |
| Authentication line on official mails | | |
| Reply from IITJ IT about an Internal app | | |

**Go** when consent is allowed. **Wait for IT** when it is blocked.

## Clean up
Remove the test app at https://myaccount.google.com/connections. Keep the project only if you will use it for the pilot.

## Draft mail to IITJ IT
> **Subject:** Request: a Google Workspace "Internal" app for a student project (AskIITJ)
>
> Dear Sir/Madam,
>
> I am a student at IIT Jodhpur building AskIITJ, an unofficial assistant that answers students' questions from public institute documents and links to the source.
>
> I would like to add an optional feature: a student can connect their own iitj.ac.in mailbox and ask questions such as "when is my fee due?". It is planned, not built, and I would like your guidance first.
>
> **How it would work**
> - Each student chooses to connect, on Google's own consent page, and can disconnect at any time.
> - Access is read-only (`gmail.readonly`). The app cannot send, change or delete mail.
> - Emails are never stored. For each question, a few matching mails are read, used for the answer and discarded.
> - We would store only the consent record, any senders the student adds, the ids of mails already checked, and a list of deadlines. A deadline is a short title taken from the mail with phone and roll numbers removed, its date, its type and the id of the mail.
> - The mails used for an answer are sent to an external AI provider, with phone and roll numbers removed but names not removed. We would use a provider setting that does not train on this data.
>
> **What I am asking**
> 1. Does the institute allow students to grant a third-party app read-only Gmail access?
> 2. Could you mark our app (its client ID) as "Trusted" in the Workspace API controls, so that students are allowed to connect it?
> 3. If you prefer an app owned by the institute: could a Google Cloud project of the institute host this as an "Internal" app, limited to iitj.ac.in accounts, and would internal apps be trusted for Gmail?
> 4. Is there a security or data-protection review I should complete, and whose approval is needed?
>
> Until I hear from you, I would limit any trial to a small group of volunteers. If you would prefer that no trial takes place, please tell me and I will not run one.
>
> I am happy to share the design or give a short demonstration.
>
> Regards,
> [Name, programme, roll number]
