# CDMP Attachment Watcher

This repository is the home of the CDMP Application Watcher. It is separate from Board Tracker and from the older `cdmp-scraper` repository.

The workflow below is the October 8, 2026 version from Board Tracker commit `d23fa83` on `cursor/cdmp-attachment-watcher-532e`.

Cloud Agents for this repository use `.cursor/environment.json`. Setup rebuilds the n8n export and checks that it is complete. The watcher itself runs in n8n, not in this environment.

If `workflows/cdmp-attachment-watcher.json` is not in the checkout yet, run `python3 scripts/materialize-workflow.py` before importing it into n8n.


## Executive Summary

This n8n workflow watches seven Miami-Dade County Comprehensive Development Master Plan (CDMP) applications on the public EnerGov portal. The county portal does not send alerts. On weekday mornings and afternoons the workflow checks each application, and when something new appears it emails the policy team.

New PDFs are saved into the private Microsoft 365 group **CDMP**, in a folder named for the plan number (`CDMP20250017`, and so on). Each alert includes a short summary of the document. If the summary model is not connected, or the PDF is a scan with no text, the email still goes out with the county notes, the file name, and the portal link.

The workflow file is `workflows/cdmp-attachment-watcher.json`. It is published on n8n at `evergladesfoundation.app.n8n.cloud` as **CDMP Application Watcher — Weekday Digest**. Alerts go to `cdmp-alerts@evergladesfoundation.org`.

---

## What It Does

Weekdays at **8:00 AM** and **4:00 PM** (America/New_York), the workflow:

1. Reads the plan details and attachment list for each watched application
2. Compares attachment ids, status, and description with the previous run
3. Downloads each new PDF, one file at a time
4. Saves it into that application's folder in the **CDMP** SharePoint group
5. Summarizes the first pages of the PDF
6. Sends one HTML email through Outlook
7. If nothing changed, it exits without sending mail

---

## Applications Watched

| Plan | Application | Plan id |
|------|-------------|---------|
| CDMP20210005 | Limonar Development, LLC and Wonderly Holdings LLC, Et Al (aka Green City); May 2021 Cycle | `26f4d4b3-af36-48f2-9b6c-081e794a8a2b` |
| CDMP20230013 | Kelly Tractor Company; May 2023 Cycle - UDB | `85a528ca-fa52-4ba9-8a83-a24d51563e8e` |
| CDMP20230016 | 137 Avenue 8th St. Holdings, LLC Et. Al.: May 2023 Cycle - UDB | `f1ba4410-d35c-4922-a6ae-f30045c5fb83` |
| CDMP20230017 | Ferro Investment Group II LLC; May 2023 Cycle - UDB | `1bbd236b-9f2a-4e8d-88c3-8415bc1973d2` |
| CDMP20250016 | The Sanbar Corporation; May 2025 Cycle | `710ed51e-cf81-45ef-9efe-94b9b082da4e` |
| CDMP20250017 | Dade Land Advisors, LLC; May 2025 Cycle | `c9762e73-fa94-4c81-be60-9d14a52dbd8c` |
| CDMP20250019 | Krome Groves Land Trust (DRI); Out-of-Cycle 2025 | `e1bf2f89-d1ba-423b-b3c8-103dcc976b76` |

The descriptions above are the labels stored in the workflow. Each run replaces them with the description currently on the county record.

County page for an application:

`https://energov.miamidade.gov/EnerGov_Prod/SelfService#/plan/{planId}?tab=attachments`

---

## How The County Portal Is Read

The Attachments tab is a public page. The workflow calls the same API the page uses. No county login is required.

Base URL: `https://energov.miamidade.gov/energov_prod/selfservice/api`

Headers on every request:

- `tenantId: 1`
- `Tyler-TenantUrl: MiamiDadeProd`
- `Tyler-Tenant-Culture: en-US`

| Call | Purpose |
|------|---------|
| `GET /energov/plans/{planId}` | Plan number, status, description, address |
| `GET /energov/entity/attachments/search/entityattachments/{planId}/2/true` | Full attachment list. Module `2` is Plan. |
| `GET /energov/attachments/metadata/` with header `FileID` | File size and download token |
| `GET /energov/attachments/rangedownload/` with `FileToken` and a `range` header | File bytes, 1 MB at a time |

Each attachment row includes `AttachmentID`, `FileName`, `AddedOn`, `AttachmentGroupName` (Letters, DERM Review Memo, Traffic Study, and so on), and county `Notes`.

New files are detected by `AttachmentID`, not by file name. The county reuses names. CDMP20230016 has two different files that share the name "Deferral Request No. 11".

This API is the portal's own interface, not a published integration contract. It keeps working for as long as the public Attachments tab works. A failure on one application does not stop the other six.

---

## Node Architecture

| # | Node | Purpose |
|---|------|---------|
| 1 | **Schedule: weekdays 8am & 4pm** | Cron `0 8 * * 1-5` and `0 16 * * 1-5` |
| 2 | **Define watched plans** | The seven applications, the email recipient, and the CDMP SharePoint site |
| 3 | **Fetch plan and attachments** | Loads each plan and its current file list |
| 4 | **Dedupe (static data)** | Decides what is new. Does not save that decision until the email has been sent |
| 5 | **Should notify?** | Quiet exit when nothing changed |
| 6 | **Has new documents?** | Setup, status, and error alerts skip the download path |
| 7 | **Loop one document** | One PDF at a time, so a large file is not held with the others |
| 8 | **Download PDF** | Metadata, then 1 MB ranges |
| 9 | **Get CDMP folder / Create CDMP folder** | Finds or creates the plan-number folder in the CDMP group |
| 10 | **Upload to CDMP SharePoint** | Saves the PDF into that folder |
| 11 | **Extract PDF text** | First 8 pages |
| 12 | **Summarize document** | Claude writes the Summary section. If the PDF has no text, that section says so and summarizes the file name and plan fields |
| 13 | **Build alert email / Send via Outlook (O365)** | One email for the whole run |
| 14 | **Commit seen state** | Records the new attachment ids after the email is sent |
| 15 | **Time saved: checked applications** | Records 2 minutes for each application whose county record was checked |
| 16 | **Time saved: filed a document** | Records 15 minutes for each new PDF that was downloaded and summarized |
| 17 | **Time saved: sent a change alert** | Records 5 minutes when the email has no new PDF |

A failed execution does not send that digest. n8n then runs **CDMP Application Watcher — Error Notification**, which emails the same recipient.

---

## First Run

These seven applications already have several hundred documents. The first time the workflow sees an application, it records every current attachment id, the status, and the description. It does not download that backlog.

That first run sends one setup email: which applications are now watched, how many existing documents were skipped, and the SharePoint folder name for each. The next run alerts only on files and status or description changes that were not in that snapshot.

Adding an eighth application later behaves the same way. The new application is seeded. The applications already being watched are checked for new files in the same run.

Seen ids are written only after Outlook accepts the email. If the send fails, the next run tries the same alert again.

---

## SharePoint Group CDMP

Files go to the private Microsoft 365 group **CDMP** at `https://evergladesfoundation.sharepoint.com/sites/CDMP`.

Each application gets a folder named with its plan number at the root of that group's document library:

```
CDMP group document library
  CDMP20210005
  CDMP20230013
  CDMP20230016
  CDMP20230017
  CDMP20250016
  CDMP20250017
  CDMP20250019
```

The workflow creates a missing folder. It does not create the group or the site.

The SharePoint upload step accepts files under **4 MB**. A larger PDF is still summarized when it can be read, and the email includes the county portal link instead of a SharePoint link. Files over **40 MB** are not downloaded. The alert still names the file and links to the county page.

Saved file names look like `2026-10-01_Transit_Review_CDMP20250017_c9762e73.pdf`, so a repeated county file name does not overwrite an older upload.

---

## Email

Subject examples:

- `[CDMP] Watcher is live — 7 applications, 585 existing documents skipped`
- `[CDMP] 2 new documents — CDMP20250016, CDMP20250017`
- `[CDMP] 1 application change — CDMP20250019`

Each new document is its own block. Plan Number, Description, File Name, Added On, Added By, and Notes come from the county record. The Summary section follows. View the plan always opens the county attachments page. Download opens the saved SharePoint file when the upload succeeded, and the county attachments page otherwise.

When the PDF text can be read, Claude writes two to four paragraphs about that text and bolds the file name. When the PDF cannot be read, the Summary section still goes out in this shape:

```
Summary:
I don't have access to the actual PDF file or attachment you're referring to. I can only see the metadata you've provided about the document (plan number, description, filename, who added it, date, and notes).
Based solely on the filename and metadata you've shared, I can offer this limited summary:
**Exhibit H - Conceptual Stormwater Master Plan V3.pdf** appears to be a conceptual stormwater management plan submitted as part of the Krome Groves Land Trust Development of Regional Impact (DRI) application, which is an out-of-cycle Comprehensive Development Master Plan (CDMP) amendment for 2025. The document is likely the third version of a preliminary drainage and stormwater infrastructure plan for the proposed development.
If you need a detailed summary of the actual content, you would need to share the text or contents of the PDF directly.
View the plan: https://energov.miamidade.gov/EnerGov_Prod/SelfService#/plan/e1bf2f89-d1ba-423b-b3c8-103dcc976b76?tab=attachments
Download: https://energov.miamidade.gov/EnerGov_Prod/SelfService#/plan/e1bf2f89-d1ba-423b-b3c8-103dcc976b76?tab=attachments
```

A status or description change is included in the same email. A county check that fails is included too, and that application's previous snapshot is left unchanged.

---

## Setup In n8n

1. Import `workflows/cdmp-attachment-watcher.json`.
2. Set the instance timezone to **America/New_York** (Settings → General), the same setting the news digests use. The cron expressions are 8:00 and 16:00 in that timezone.
3. `NOTIFY_TO` is `cdmp-alerts@evergladesfoundation.org`. The SharePoint site is `https://evergladesfoundation.sharepoint.com/sites/CDMP`.
4. **Get CDMP folder**, **Create CDMP folder**, and **Upload to CDMP SharePoint** use the connected Microsoft SharePoint account. The subdomain on that credential is `evergladesfoundation`. New PDFs under 4 MB are saved into a folder named for the plan number.
5. **Send via Outlook (O365)** uses the existing Outlook credential (`Microsoft Outlook OAuth2 API`).
6. **Summarize document** uses Claude (`claude-haiku-5-5`) through the Anthropic account already saved in n8n. Claude reads the extracted PDF text and writes the Summary section. If the PDF has no text, or Claude does not respond, that section says the PDF was not read and summarizes the file name and plan fields.
7. The workflow is already published. It runs weekdays at 8:00 AM and 4:00 PM Eastern.
8. **Estimated time saved** is Dynamic. Insights adds the three Track Time Saved nodes the run reaches.
9. **Error Workflow** is **CDMP Application Watcher — Error Notification**. On `evergladesfoundation.app.n8n.cloud` the watcher already points at that workflow. On a new instance, import `workflows/cdmp-error-notification.json` first, then select it in the watcher's Error Workflow setting. The export stores the id from the current instance.

The site address is `https://evergladesfoundation.sharepoint.com/sites/CDMP`. The workflow addresses that site as `evergladesfoundation.sharepoint.com:/sites/CDMP`, which is the path form of the same URL. Plan folders are created in that site's document library.

The SharePoint credential needs permission to read and write files in the CDMP group. The Outlook credential does not include that permission.

---

## Adding An Application

Add one object to the `PLANS` array in **Define watched plans**:

```javascript
{
  planId: 'the-id-after-plan/',
  planNumber: 'CDMP20260001',
  description: 'Applicant; cycle',
}
```

The plan id is the segment after `#/plan/` in the county URL. The folder name will be the plan number. The first run that includes the new id seeds existing files and does not download them.

---

## Error Notification

County failures for a single application stay in the regular alert. The other applications are still checked.

If the execution itself stops — Outlook rejects the message, a node throws, or the schedule cannot start — n8n runs `workflows/cdmp-error-notification.json`. That workflow emails `cdmp-alerts@evergladesfoundation.org` with the workflow name, the node that stopped, the error message, and a link to the execution when n8n saved one.

Seen attachment ids are written only after Outlook accepts the alert. When the failure happens before that step, the next weekday run sends the same alert again.

## Time Saved

The watcher's estimated time saved is Dynamic. n8n sums the Track Time Saved nodes a production run actually reaches and shows the total in Insights. Manual runs are not included. The error notification workflow does not add time saved.

| What the run did | Minutes recorded |
|------------------|------------------|
| Each application checked on the county portal | 2 |
| Each new PDF downloaded and summarized | 15 |
| A setup, status, or county-check email with no new PDF | 5 |

A quiet run of the seven applications records 14 minutes. A run that files two new PDFs records 44 minutes. These numbers estimate the manual portal check, filing, and summary. Edit the minutes on the node to change them. Adding an application adds 2 minutes, because the check is counted once per application.

## Failure Behavior

| What failed | What the email does |
|-------------|---------------------|
| One application cannot be loaded | The other applications are still checked. The email names the failure. That application's seen list is not cleared. |
| A PDF cannot be downloaded | The alert still names the file and links to the county page. |
| SharePoint is not configured, or the file is over 4 MB | The alert explains why it was not saved and links to the county page. |
| Folder lookup or upload fails | The alert says it was not saved and includes the error. |
| Text extraction or the summary model fails | The alert says the PDF text was not available and summarizes the file name, county notes, and plan fields. |
| Outlook send fails | Seen ids are not saved. The next run sends the same alert again. |

---

## Seen-State Store

State lives in the workflow's static data under `plans`, keyed by plan id. Each entry holds the last status, the last description, and the attachment ids from the last successful check.

Clearing the static data makes the next run a fresh setup: it seeds current files, sends the setup email, and does not download the backlog.

---

## Limits

- The county API is unofficial. A portal redesign can break the requests.
- SharePoint simple upload stops at 4 MB per file. Larger county packages are flagged and linked, not copied into the group.
- Downloads stop at 40 MB.
- The summary uses the first 8 pages, clipped to about 12,000 characters.
- The schedule is weekdays only. A file posted Friday evening is picked up Monday at 8:00 AM.
