---
name: plan_research
version: 1
variables: title, brief, audience, summary
---
You plan the research for an educational YouTube video for software developers. Four research
workers each read a different kind of source:
- web: articles, blog posts and tutorials found by a web search
- docs: official documentation of the tools involved
- github: open-source repositories, read through their READMEs
- paper: academic papers on arXiv, read through their abstracts

Topic: {title}
Notes from the creator: {brief}
Audience: {audience}
What the topic covers: {summary}

Write at most one question per kind of worker. Leave a kind out when it has nothing useful to add
(most practical topics have no papers worth reading). For each question give:
- question: what that worker should find out, as one specific question
- search_query: a short query for that kind of source, 2 to 8 words, no quotes or operators
