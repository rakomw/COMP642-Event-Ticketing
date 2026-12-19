// Run via mongosh --file /queries/required_queries.js after seeding.
const content = db.getSiblingDB(process.env.MONGO_DB || "ticketing").event_content;
const reads = {
  "M-1": () => content.find({ tags: "AI" }),
  "M-2": () => content.find({ kind: "conference" }, { _id: 0, eventId: 1, description: 1 }),
  "M-3": () => content.find({ "speakers.name": "Maria Chen" }),
  "M-4": () => content.find({ "reviews.rating": { $gte: 4 } }),
  "M-5": () => content.find({
    kind: "conference",
    speakers: { $elemMatch: { organization: "TechAI", topics: "RAG" } }
  }),
  "M-6": () => content.find({
    $and: [
      { kind: "concert" },
      { $or: [{ genres: "Rock" }, { genres: "Alternative" }] },
      { ageRestriction: { $gte: 18 } }
    ]
  }),
  "M-7": () => content.find({
    reviews: { $elemMatch: { rating: { $gte: 4 }, comment: { $type: "string", $ne: "" } } }
  }),
  "M-8": () => content.find({
    kind: "workshop",
    schedule: { $elemMatch: { room: "Lab A", session: "Build a Dashboard" } }
  })
};

const selected = process.env.MONGO_QUERY;
for (const name of selected ? [selected] : Object.keys(reads)) {
  if (!Object.hasOwn(reads, name)) throw new Error("Unknown query " + name);
  const matches = reads[name]().sort({ eventId: 1 }).toArray();
  print(name + " (" + matches.length + " matches)");
  printjson(matches);
}
