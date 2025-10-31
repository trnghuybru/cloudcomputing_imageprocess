import React, { useEffect, useState } from "react";
import axios from "axios";
import S3FileUpload from "./components/S3FileUpload";
import DocDetailModal from "./components/DocDetailModal";

const DOCS_API =
  "https://g1np2rev6d.execute-api.ap-northeast-1.amazonaws.com/docs";

export default function App() {
  const [docs, setDocs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [docDetail, setDocDetail] = useState(null);

  useEffect(() => {
    let mounted = true;
    (async () => {
      setLoading(true);
      try {
        const res = await axios.get(DOCS_API);
        if (mounted && res?.data)
          setDocs(Array.isArray(res.data.items) ? res.data.items : []);
      } catch (e) {
        if (mounted) setError(e.message || "Failed to fetch docs");
      } finally {
        if (mounted) setLoading(false);
      }
    })();
    return () => {
      mounted = false;
    };
  }, []);

  async function openDetail(d) {
    try {
      const res = await axios.get(`${DOCS_API}/${d.doc_id}?include_items=true`);
      setDocDetail(res.data);
    } catch (e) {
      setError(e.message || "Failed to load detail");
    }
  }

  return (
    <div className="min-h-screen bg-gray-50 p-6">
      <div className="max-w-4xl mx-auto bg-white rounded shadow p-6">
        <h1 className="text-2xl font-bold mb-4">Quiz Document Extracter</h1>
        <S3FileUpload />

        <div className="mt-6">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-lg font-semibold">Documents</h2>
            <button
              className="px-3 py-1 bg-blue-600 text-white rounded"
              onClick={() => {
                setDocs([]);
                setError("");
                window.location.reload();
              }}
            >
              Refresh
            </button>
          </div>

          {loading && <div>Loading...</div>}
          {error && <div className="text-red-600">{error}</div>}

          {docs.map((d) => (
            <div
              key={d.doc_id}
              className="p-3 border rounded mb-2 cursor-pointer"
              onClick={() => openDetail(d)}
            >
              <div className="font-medium">{d.doc_id}</div>
              <div className="text-sm text-gray-500">
                {d.source_bucket} / {d.source_key}
              </div>
            </div>
          ))}
        </div>
        {docDetail && (
          <DocDetailModal
            docDetail={docDetail}
            setDocDetail={setDocDetail}
            onClose={() => setDocDetail(null)}
          />
        )}
      </div>
    </div>
  );
}
