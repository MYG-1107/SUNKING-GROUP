# SUNKING GROUP website

Official website: [https://sunkinggroup.org/](https://sunkinggroup.org/)

This is a static Jekyll website hosted through GitHub Pages. The site brings together management education, programme information, professional training, consulting, leadership information and editorial resources.

## Main sections

- **Education and programmes:** undergraduate, postgraduate, certificate, diploma and doctoral research guidance, plus existing MBA and DBA summaries.
- **Training:** leadership development, workplace communication, emotional intelligence, team performance and change management.
- **Consulting:** business and management, people and HR, and education and research advisory.
- **Insights:** practical articles and research notes. A separate library of 50 unlisted editorial guides lives under `/blogs/`; those pages are excluded from public navigation and the Insights index, but are included in `sitemap.xml` and linked contextually to one another for crawler discovery.
- **Stories:** publication standards for learner and client stories. Testimonials and measurable outcomes must be supported by evidence and permission.
- **Information centre:** central directory for organisation, academic, service and governance information, including the [missing information and publication checklist](/information/missing-details/).

## Shared site components

- `_includes/header.html` and `_includes/footer.html` provide site-wide navigation and footer content.
- `_includes/google-tag.html` initialises Google Tag Manager (`GTM-PV8P6DSV`).
- `_layouts/content.html` provides a reusable SEO-aware layout for new content pages.
- `assets/site.css` and `assets/site.js` contain shared presentation and interaction behaviour.

- The Blog Library at `/blogs/` renders a searchable grid from article front matter. Each article uses one locally stored, topic-matched photograph in its reading view and in the archive card; source, creator and licence details are retained in article metadata.
- `scripts/sync_unique_article_images.py` refreshes the local article photo library from Openverse and Wikimedia Commons. It stores optimized WebP assets, retains attribution and licence links, and checks article relevance and perceptual similarity before assigning images.

The contact form is designed for a static site: it prepares an email draft in the visitor's default mail application. It does not directly send, store or track the contents of an enquiry. Consultation and registration buttons therefore request contact; they do not confirm an appointment or enrolment.

## Build and quality checks

The project uses Jekyll. With Ruby and Jekyll 3.10 installed:

```bash
jekyll build --trace
python scripts/audit_site.py _site
```

The GitHub Actions workflow at `.github/workflows/site-quality.yml` runs the same build and static QA checks for pull requests and pushes to `main`. The audit validates page metadata, canonical URLs, Google Tag Manager, JSON-LD, navigation, image alt attributes, local references and sitemap entries. It also checks that every `/blogs/` article has Article metadata and structured data, appears in the sitemap and is not linked from the public site pages.

## Publishing and verification

Before publishing programme or service claims, confirm current provider information, entry rules, fees, timelines, awarding arrangements and recognition. The public SSBM Geneva partner directory names SUNKING GROUP, while this site uses the SUNKING GROUP name; do not imply that the entities or agreement are the same unless current written evidence confirms the relationship. Add testimonials, case studies, learner achievements and metrics only after verifying the source and securing publication permission.

The missing-information checklist is intentionally transparent: it records organisation-specific facts and operational evidence that have not yet been supplied or approved. The academic appeals guidance is general only; each provider's appeal contact, grounds and deadlines must be confirmed from its current regulations. Public profile details (such as founding year, locations and linked domains) are labelled as profile-published rather than treated as legal registration facts. Replace remaining gaps with verified details only after the responsible owner has confirmed them.
