# MongoDB event content

The `event_content` collection links to PostgreSQL by a unique integer `eventId`. A conference stores speaker and schedule records. A concert stores performer and genre arrays. A workshop can store materials and a schedule. Reviews are embedded with a SQL user ID and a BSON Date.

Conference example

```javascript
{
  eventId: 1010001,
  kind: "conference",
  description: "Program and guest information for AI and Data Science Conference.",
  tags: ["AI", "Data Science"],
  speakers: [{name: "Maria Chen", organization: "TechAI", topics: ["RAG", "Generative AI"]}],
  schedule: [{time: "09:00", session: "Opening Keynote", room: "Grand Ballroom"}],
  reviews: [{userId: 2, rating: 5, comment: "Excellent speakers.", createdAt: ISODate("2026-10-15T00:00:00Z")}]
}
```

Concert example

```javascript
{
  eventId: 1010002,
  kind: "concert",
  performers: ["Signal Coast", "Static Pines"],
  genres: ["Rock", "Alternative"],
  ageRestriction: 18,
  tags: ["Live Music"],
  reviews: []
}
```

Multikey indexes cover `tags`, `speakers.name`, `genres`, and `reviews.rating`. They give the corresponding array and nested-field filters an index option. With only 12 seeded documents, a collection scan can still be cheaper. The SQL event and user references are application-level identifiers. A growing production review workload would need a size policy or a separate reviews collection to avoid the BSON document limit.
