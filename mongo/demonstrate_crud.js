const content = db.getSiblingDB(process.env.MONGO_DB || "ticketing").event_content;
const id = new ObjectId();
const document = { _id: id, eventId: -Date.now(), kind: "demo", tags: [] };
assert(content.insertOne(document).acknowledged, "Temporary document was not inserted");
try {
  assert(content.findOne({ _id: id }).kind === "demo", "Temporary document was not found");
  const update = content.updateOne({ _id: id }, { $addToSet: { tags: "Demo" } });
  assert(update.modifiedCount === 1, "Temporary document was not updated");
  const projection = content.findOne({ _id: id }, { _id: 0, tags: 1 });
  assert(projection.tags[0] === "Demo", "Updated tag was not found");
  printjson(projection);
  printjson(content.getIndexes());
} finally {
  assert(content.deleteOne({ _id: id }).deletedCount === 1, "Temporary document was not deleted");
}
assert(content.findOne({ _id: id }) === null, "Temporary document still exists");
print("Temporary document inserted, read, updated and deleted.");
