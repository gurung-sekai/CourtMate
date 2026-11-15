"""Demonstrate CourtMate's TF-IDF similarity search."""

from engine.vectoriser import TfidfVectoriser


# Example sentences that CourtMate will compare.
documents = [
    "book badminton court",
    "cancel my booking",
    "check tennis availability"
]

# Create the vectoriser and learn from the example sentences.
vectoriser = TfidfVectoriser()
vectoriser.fit(documents)

# Search for sentences similar to the user's query.
query = "book badminton"

print(f"User query: {query}\n")

for index, score in vectoriser.search(query):
    print(f"{score:.3f} - {documents[index]}")
