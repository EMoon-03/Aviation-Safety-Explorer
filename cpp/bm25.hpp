// BM25 full-text search over report narratives.
//
// In-memory inverted index: term -> postings list of (document index, term frequency).
// Scoring uses the Lucene-style non-negative IDF:
//   idf(t)   = ln(1 + (N - df + 0.5) / (df + 0.5))
//   score(d) = sum over query terms t of idf(t) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * |d| / avgdl))
//
// Tokenization: maximal runs of ASCII letters/digits, lowercased. The Python
// reference implementation in avsafe/search.py uses the same rule so results match.

#pragma once

#include <cstdint>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

namespace avsafe {

std::vector<std::string> tokenize(const std::string& text);

class BM25Index {
public:
    explicit BM25Index(double k1 = 1.2, double b = 0.75);

    // Adds a document. Ids are opaque strings returned by search().
    void add(const std::string& id, const std::string& text);

    // Top-k documents for the query, best first. Ties break by insertion order.
    std::vector<std::pair<std::string, double>> search(const std::string& query, std::size_t k) const;

    // Same as search(), but only documents with allowed[i] == true can be returned
    // (i is insertion order). Corpus statistics (N, df, avgdl) still use every
    // document, so a filter changes which results appear, never their scores.
    std::vector<std::pair<std::string, double>> search_masked(const std::string& query, std::size_t k,
                                                              const std::vector<bool>& allowed) const;

    // Releases spare vector capacity after the last add(). Postings lists grow by
    // doubling, so this can return a large share of the index's memory.
    void compact();

    // Approximate heap bytes held by the index.
    std::size_t memory_bytes() const;

    std::size_t size() const { return ids_.size(); }
    std::size_t vocab_size() const { return vocab_.size(); }

private:
    struct Posting {
        std::uint32_t doc;
        std::uint32_t tf;
    };

    std::vector<std::pair<std::string, double>> search_impl(const std::string& query, std::size_t k,
                                                            const std::vector<bool>* allowed) const;

    double k1_;
    double b_;
    std::uint64_t total_len_ = 0;
    std::vector<std::string> ids_;
    std::vector<std::uint32_t> doc_len_;
    std::unordered_map<std::string, std::uint32_t> vocab_;
    std::vector<std::vector<Posting>> postings_;
};

}  // namespace avsafe
