#include "bm25.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <unordered_set>

namespace avsafe {

namespace {

inline bool is_token_char(unsigned char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9');
}

inline char ascii_lower(unsigned char c) {
    return (c >= 'A' && c <= 'Z') ? static_cast<char>(c - 'A' + 'a') : static_cast<char>(c);
}

}  // namespace

std::vector<std::string> tokenize(const std::string& text) {
    std::vector<std::string> tokens;
    std::string current;
    for (unsigned char c : text) {
        if (is_token_char(c)) {
            current.push_back(ascii_lower(c));
        } else if (!current.empty()) {
            tokens.push_back(std::move(current));
            current.clear();
        }
    }
    if (!current.empty()) tokens.push_back(std::move(current));
    return tokens;
}

BM25Index::BM25Index(double k1, double b) : k1_(k1), b_(b) {
    if (k1 < 0.0) throw std::invalid_argument("k1 must be >= 0");
    if (b < 0.0 || b > 1.0) throw std::invalid_argument("b must be in [0, 1]");
}

void BM25Index::add(const std::string& id, const std::string& text) {
    const auto doc = static_cast<std::uint32_t>(ids_.size());
    const auto tokens = tokenize(text);

    std::unordered_map<std::string, std::uint32_t> tf;
    for (const auto& t : tokens) ++tf[t];

    for (auto& [term, count] : tf) {
        auto it = vocab_.find(term);
        std::uint32_t term_id;
        if (it == vocab_.end()) {
            term_id = static_cast<std::uint32_t>(postings_.size());
            vocab_.emplace(term, term_id);
            postings_.emplace_back();
        } else {
            term_id = it->second;
        }
        postings_[term_id].push_back({doc, count});
    }

    ids_.push_back(id);
    doc_len_.push_back(static_cast<std::uint32_t>(tokens.size()));
    total_len_ += tokens.size();
}

void BM25Index::compact() {
    for (auto& plist : postings_) plist.shrink_to_fit();
    postings_.shrink_to_fit();
    ids_.shrink_to_fit();
    doc_len_.shrink_to_fit();
}

std::size_t BM25Index::memory_bytes() const {
    std::size_t bytes = postings_.capacity() * sizeof(std::vector<Posting>);
    for (const auto& plist : postings_) bytes += plist.capacity() * sizeof(Posting);
    for (const auto& id : ids_) bytes += sizeof(std::string) + id.capacity();
    for (const auto& [term, _] : vocab_) bytes += sizeof(std::string) + term.capacity() + 16;
    bytes += doc_len_.capacity() * sizeof(std::uint32_t);
    return bytes;
}

std::vector<std::pair<std::string, double>> BM25Index::search(const std::string& query,
                                                              std::size_t k) const {
    return search_impl(query, k, nullptr);
}

std::vector<std::pair<std::string, double>> BM25Index::search_masked(const std::string& query, std::size_t k,
                                                                     const std::vector<bool>& allowed) const {
    if (allowed.size() != ids_.size()) {
        throw std::invalid_argument("mask length must equal the number of documents");
    }
    return search_impl(query, k, &allowed);
}

std::vector<std::pair<std::string, double>> BM25Index::search_impl(const std::string& query, std::size_t k,
                                                                   const std::vector<bool>* allowed) const {
    std::vector<std::pair<std::string, double>> results;
    const std::size_t n_docs = ids_.size();
    if (n_docs == 0 || k == 0) return results;

    const double avgdl = static_cast<double>(total_len_) / static_cast<double>(n_docs);
    const double n = static_cast<double>(n_docs);

    // Each distinct query term counts once.
    std::unordered_set<std::string> seen;
    std::vector<double> scores(n_docs, 0.0);
    std::vector<std::uint32_t> touched;

    for (const auto& term : tokenize(query)) {
        if (!seen.insert(term).second) continue;
        auto it = vocab_.find(term);
        if (it == vocab_.end()) continue;

        const auto& plist = postings_[it->second];
        const double df = static_cast<double>(plist.size());
        const double idf = std::log(1.0 + (n - df + 0.5) / (df + 0.5));

        for (const auto& p : plist) {
            if (allowed != nullptr && !(*allowed)[p.doc]) continue;
            const double tf = static_cast<double>(p.tf);
            const double norm = k1_ * (1.0 - b_ + b_ * static_cast<double>(doc_len_[p.doc]) / avgdl);
            if (scores[p.doc] == 0.0) touched.push_back(p.doc);
            scores[p.doc] += idf * tf * (k1_ + 1.0) / (tf + norm);
        }
    }

    auto better = [&scores](std::uint32_t a, std::uint32_t b) {
        if (scores[a] != scores[b]) return scores[a] > scores[b];
        return a < b;
    };
    const std::size_t top = std::min(k, touched.size());
    std::partial_sort(touched.begin(), touched.begin() + static_cast<std::ptrdiff_t>(top), touched.end(), better);

    results.reserve(top);
    for (std::size_t i = 0; i < top; ++i) {
        results.emplace_back(ids_[touched[i]], scores[touched[i]]);
    }
    return results;
}

}  // namespace avsafe
