#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "bm25.hpp"

namespace py = pybind11;

PYBIND11_MODULE(_bm25, m) {
    m.doc() = "C++ BM25 search engine for avsafe";

    m.def("tokenize", &avsafe::tokenize, py::arg("text"),
          "Split text into lowercase ASCII alphanumeric tokens.");

    py::class_<avsafe::BM25Index>(m, "BM25Index")
        .def(py::init<double, double>(), py::arg("k1") = 1.2, py::arg("b") = 0.75)
        .def("add", &avsafe::BM25Index::add, py::arg("id"), py::arg("text"))
        .def(
            "add_many",
            [](avsafe::BM25Index& self, const std::vector<std::string>& ids,
               const std::vector<std::string>& texts) {
                if (ids.size() != texts.size()) {
                    throw std::invalid_argument("ids and texts must have the same length");
                }
                // Strings are already copied out of Python objects, so indexing can run without the GIL.
                py::gil_scoped_release release;
                for (std::size_t i = 0; i < ids.size(); ++i) self.add(ids[i], texts[i]);
            },
            py::arg("ids"), py::arg("texts"), "Add many documents in one call.")
        .def("search", &avsafe::BM25Index::search, py::arg("query"), py::arg("k") = 10,
             py::call_guard<py::gil_scoped_release>(), "Top-k (id, score) pairs, best first.")
        .def("search_masked", &avsafe::BM25Index::search_masked, py::arg("query"), py::arg("k"),
             py::arg("allowed"), py::call_guard<py::gil_scoped_release>(),
             "Like search(), restricted to documents where allowed[i] is True (insertion order).")
        .def("compact", &avsafe::BM25Index::compact, "Release spare capacity once indexing is done.")
        .def_property_readonly("memory_bytes", &avsafe::BM25Index::memory_bytes)
        .def("__len__", &avsafe::BM25Index::size)
        .def_property_readonly("vocab_size", &avsafe::BM25Index::vocab_size);
}
