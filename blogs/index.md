---
layout: content
title: "SUNKING GROUP Blog Library | Business, Leadership, Training and Research"
description: "Browse practical SUNKING GROUP articles on business consulting, leadership, people management, corporate training, education and postgraduate research."
keywords: "SUNKING GROUP blog, business management articles, leadership guides, corporate training resources, HR insights, research guides"
permalink: /blogs/
section_title: Insights
section_url: /insights/
eyebrow: Practical business and professional guides
page_heading: "Business, leadership, training and research guides"
summary: "Explore individual articles with practical frameworks, checklists and questions for managers, employees, learners and organisations."
schema_type: WebPage
breadcrumb_label: "Blog Library"
og_image: /assets/og-image.png
og_image_alt: "SUNKING GROUP — practical business, leadership, training and research guides"
cta_title: "Need help with a business or learning challenge?"
cta_text: "Explore SUNKING GROUP Education, Training and Consulting services or discuss your organisation's requirements with the team."
cta_url: /contact/
cta_label: "Contact SUNKING GROUP"
wide_content: true
---

<p class="blog-library-intro">Browse practical guides for managers, business owners, professionals, learners and researchers. Each article includes clear explanations, practical steps and questions you can apply to your work or studies.</p>
<p class="blog-library-intro-links">Looking for broader perspectives? Explore the <a href="/insights/">Insights collection</a>, or learn about our <a href="/consulting/business-management/">consulting</a>, <a href="/training/">training</a> and <a href="/education/">education</a> services.</p>

<div class="blog-library-tools">
  <label class="blog-library-search-label" for="blog-library-search">Find an article</label>
  <input class="blog-library-search" id="blog-library-search" type="search" placeholder="Search topics, skills or keywords…" autocomplete="off">
  <p class="blog-library-result-count" id="blog-library-result-count" aria-live="polite"></p>
</div>

{% assign blog_articles = site.pages | where: "schema_type", "Article" | where_exp: "item", "item.url contains '/blogs/'" | sort: "page_heading" %}
{% assign blog_sections = blog_articles | map: "article_section" | uniq | sort %}
{% for section in blog_sections %}
  {% assign section_articles = blog_articles | where: "article_section", section %}
  <section class="blog-topic-group" data-blog-group aria-labelledby="blog-section-{{ forloop.index }}">
    <div class="blog-topic-heading">
      <h2 id="blog-section-{{ forloop.index }}">{{ section | escape }}</h2>
      <span>{{ section_articles.size }} guides</span>
    </div>
    <div class="blog-card-grid">
      {% for article in section_articles %}
      <article class="blog-card" data-blog-card data-search="{{ article.page_heading | escape }} {{ article.summary | default: article.description | escape }} {{ section | escape }} {{ article.keywords | escape }}">
        <a class="blog-card-image-link" href="{{ article.url | relative_url }}" tabindex="-1" aria-hidden="true">
          {% if article.article_image %}
          <img src="{{ article.article_image | relative_url }}" alt="{{ article.article_image_alt | default: article.page_heading | escape }}" width="1200" height="800" loading="lazy" decoding="async">
          {% else %}
          <span class="blog-card-image-placeholder" aria-hidden="true"><span>SUNKING GROUP</span><strong>{{ section | escape }}</strong></span>
          {% endif %}
        </a>
        <div class="blog-card-content">
          <p class="blog-card-category">{{ section | escape }}</p>
          <h3><a href="{{ article.url | relative_url }}">{{ article.page_heading | escape }}</a></h3>
          <p class="blog-card-summary">{{ article.summary | default: article.description | strip_html | strip | truncate: 185 | escape }}</p>
          <a class="blog-card-read-link" href="{{ article.url | relative_url }}">Read article <span aria-hidden="true">→</span></a>
        </div>
      </article>
      {% endfor %}
    </div>
  </section>
{% endfor %}

<p class="blog-library-empty" id="blog-library-empty" hidden>No articles match that search. Try another topic or keyword.</p>

<script>
(function () {
  const input = document.getElementById("blog-library-search");
  const cards = Array.from(document.querySelectorAll("[data-blog-card]"));
  const groups = Array.from(document.querySelectorAll("[data-blog-group]"));
  const count = document.getElementById("blog-library-result-count");
  const empty = document.getElementById("blog-library-empty");
  if (!input || !count || !empty) return;

  function updateResults() {
    const query = input.value.trim().toLocaleLowerCase();
    let visible = 0;

    cards.forEach(function (card) {
      const text = (card.getAttribute("data-search") || "").toLocaleLowerCase();
      const matches = !query || text.includes(query);
      card.hidden = !matches;
      if (matches) visible += 1;
    });

    groups.forEach(function (group) {
      group.hidden = !group.querySelector("[data-blog-card]:not([hidden])");
    });

    count.textContent = query
      ? visible + (visible === 1 ? " article found" : " articles found")
      : cards.length + (cards.length === 1 ? " article available" : " articles available");
    empty.hidden = visible !== 0;
  }

  input.addEventListener("input", updateResults);
  updateResults();
})();
</script>
