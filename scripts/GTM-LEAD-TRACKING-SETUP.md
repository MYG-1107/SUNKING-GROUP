# SUNKING GROUP lead tracking setup

The website now pushes these events into the existing Google Tag Manager `dataLayer`:

| Custom event | When it fires | Suggested GA4 event |
|---|---|---|
| `sunking_call_click` | A visitor taps an India or UAE `tel:` link | `click_to_call` |
| `sunking_email_click` | A visitor taps a `mailto:` link | `email_click` |
| `sunking_contact_cta_click` | A visitor opens the Contact page from a call-to-action | `contact_cta_click` |
| `sunking_enquiry_email_draft_opened` | The contact form passes validation and opens the visitor's email application | `enquiry_email_draft_opened` |

## Publish the matching tags in GTM

1. Open the SUNKING GROUP container `GTM-PV8P6DSV`.
2. For each event above, create a **Trigger → Custom Event** with the exact custom event name.
3. Create a **Google Analytics: GA4 Event** tag and select the site's existing GA4 Google tag / configuration.
4. Set the corresponding GA4 event name from the table. For calls, map `phone_number`, `contact_region`, `page_path`, `page_title` and `link_text` as event parameters.
5. For email, contact CTA and enquiry-draft events, map `page_path`, `page_title`, `link_text`, and where supplied, `request_type` and `interest`.
6. Use GTM Preview and GA4 DebugView to test the actions on desktop and mobile. Confirm that calls, email links and contact CTAs register once per click.
7. Publish the container only after checking the configured GA4 property and the site's consent/privacy requirements.

## Privacy and contact-form behaviour

The event payload intentionally excludes visitor names, email addresses, personal telephone numbers and message text. Do not add those fields to analytics tags.

The public contact form currently opens an email draft in the visitor's default email application. The `sunking_enquiry_email_draft_opened` event records that the draft was opened; it does **not** mean the email was sent or that a lead was received by a server. Direct website submission requires a separately configured form endpoint or CRM integration.

The website code makes events available to GTM. GA4 reporting will not start until the matching triggers and tags are configured and published in the GTM container.
