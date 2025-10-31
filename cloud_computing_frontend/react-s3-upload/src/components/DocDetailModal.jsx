import React, { useState } from "react";
import axios from "axios";

const DOCS_API =
  "https://g1np2rev6d.execute-api.ap-northeast-1.amazonaws.com/docs";

export default function DocDetailModal({ docDetail, setDocDetail, onClose }) {
  const [showAddForm, setShowAddForm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");

  const [showEditForm, setShowEditForm] = useState(false);
  const [editingQuestion, setEditingQuestion] = useState(null);
  const [editingSubmitting, setEditingSubmitting] = useState(false);
  const [editingError, setEditingError] = useState("");

  const [newQuestion, setNewQuestion] = useState({
    question_number: "",
    language: "ja",
    question_text: "",
    image_placeholder: false,
    is_readable: true,
    options: [
      { label: "A", text: "" },
      { label: "B", text: "" },
      { label: "C", text: "" },
      { label: "D", text: "" },
    ],
  });

  const fetchDetail = async () => {
    try {
      const detailUrl = `${DOCS_API}/${docDetail.doc_id}?include_items=true`;
      const resp = await axios.get(detailUrl);
      setDocDetail(resp.data);
    } catch (err) {
      // ignore - caller can handle
      console.error("fetchDetail error", err);
    }
  };

  const handleDelete = async (question_number) => {
    const ok = window.confirm(`Xác nhận xóa câu ${question_number}?`);
    if (!ok) return;
    try {
      const delUrl = `${DOCS_API}/${docDetail.doc_id}/questions/${question_number}`;
      await axios.delete(delUrl);
      await fetchDetail();
    } catch (err) {
      alert(err.message || "Xóa thất bại");
    }
  };

  const handleAdd = async () => {
    setSubmitting(true);
    setSubmitError("");
    try {
      const url = `${DOCS_API}/${docDetail.doc_id}/questions`;
      await axios.post(url, {
        ...newQuestion,
        question_number: Number(newQuestion.question_number),
      });
      await fetchDetail();
      setShowAddForm(false);
      setNewQuestion({
        question_number: "",
        language: "ja",
        question_text: "",
        image_placeholder: false,
        is_readable: true,
        options: [
          { label: "A", text: "" },
          { label: "B", text: "" },
          { label: "C", text: "" },
          { label: "D", text: "" },
        ],
      });
    } catch (err) {
      setSubmitError(err.message || "Không thể tạo câu hỏi");
    } finally {
      setSubmitting(false);
    }
  };

  const handleEditSave = async () => {
    if (!editingQuestion) return;
    setEditingSubmitting(true);
    setEditingError("");
    try {
      const url = `${DOCS_API}/${docDetail.doc_id}/questions/${editingQuestion.question_number}`;
      const payload = {
        language: editingQuestion.language,
        question_text: editingQuestion.question_text,
        image_placeholder: editingQuestion.image_placeholder,
        is_readable: editingQuestion.is_readable,
        options: editingQuestion.options,
      };
      await axios.put(url, payload, {
        headers: { "Content-Type": "application/json" },
      });
      await fetchDetail();
      setShowEditForm(false);
      setEditingQuestion(null);
    } catch (err) {
      setEditingError(err.message || "Cập nhật thất bại");
    } finally {
      setEditingSubmitting(false);
    }
  };

  return (
    <>
      <div className="fixed inset-0 bg-black bg-opacity-30 flex items-center justify-center z-50">
        <div className="bg-white rounded-lg shadow-lg p-6 max-w-2xl w-full relative">
          <button
            className="absolute top-2 right-2 px-2 py-1 bg-gray-200 rounded hover:bg-gray-300"
            onClick={onClose}
          >
            Đóng
          </button>
          <h3 className="text-2xl font-bold mb-2 text-purple-700">
            Chi tiết Doc
          </h3>
          <div className="mb-2 text-sm text-gray-700">
            <div>
              <b>ID:</b> {docDetail.doc_id}
            </div>
            <div>
              <b>Ngày tạo:</b>{" "}
              {docDetail.created_at
                ? new Date(docDetail.created_at).toLocaleString()
                : ""}
            </div>
            <div>
              <b>Bucket:</b> {docDetail.source_bucket}
            </div>
            <div>
              <b>Key:</b> {docDetail.source_key}
            </div>
            <div>
              <b>Items count:</b> {docDetail.items_count}
            </div>
            <div>
              <b>Rev:</b> {docDetail.rev}
            </div>
          </div>

          <div className="flex justify-between items-center mt-4 mb-2">
            <h4 className="text-lg font-semibold">Danh sách câu hỏi</h4>
            <button
              className="px-3 py-1 bg-green-600 text-white rounded hover:bg-green-700"
              onClick={() => setShowAddForm(true)}
            >
              Thêm câu hỏi
            </button>
          </div>

          {Array.isArray(docDetail.items) && docDetail.items.length > 0 ? (
            <ul className="space-y-2 max-h-80 overflow-auto">
              {docDetail.items.map((item, idx) => (
                <li
                  key={idx}
                  className="border rounded p-2 flex justify-between items-start"
                >
                  <div>
                    <div className="font-medium">
                      Câu {item.question_number}: {item.question_text}
                    </div>
                    <div className="ml-2 mt-1">
                      {item.options.map((opt, oidx) => (
                        <div key={oidx} className="inline-block mr-3">
                          <span className="font-bold">{opt.label}:</span>{" "}
                          {opt.text}
                        </div>
                      ))}
                    </div>
                  </div>
                  <div className="ml-4 flex flex-col gap-2">
                    <button
                      className="px-2 py-1 bg-yellow-500 text-white rounded hover:bg-yellow-600 text-sm"
                      onClick={() => {
                        setEditingQuestion({ ...item });
                        setShowEditForm(true);
                      }}
                    >
                      Edit
                    </button>
                    <button
                      className="px-2 py-1 bg-red-600 text-white rounded hover:bg-red-700 text-sm"
                      onClick={() => handleDelete(item.question_number)}
                    >
                      Delete
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <div className="text-gray-500">Không có câu hỏi nào.</div>
          )}
        </div>
      </div>

      {/* Add form modal */}
      {showAddForm && (
        <div className="fixed inset-0 bg-black bg-opacity-30 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg shadow-lg p-6 max-w-2xl w-full relative">
            <button
              className="absolute top-2 right-2 px-2 py-1 bg-gray-200 rounded hover:bg-gray-300"
              onClick={() => {
                setShowAddForm(false);
                setSubmitError("");
              }}
            >
              Đóng
            </button>
            <h3 className="text-xl font-bold mb-4">Thêm câu hỏi mới</h3>
            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700">
                  Số thứ tự câu hỏi
                </label>
                <input
                  type="number"
                  value={newQuestion.question_number}
                  onChange={(e) =>
                    setNewQuestion((prev) => ({
                      ...prev,
                      question_number: e.target.value,
                    }))
                  }
                  className="mt-1 block w-full rounded-md border-gray-300 shadow-sm"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700">
                  Nội dung câu hỏi
                </label>
                <textarea
                  value={newQuestion.question_text}
                  onChange={(e) =>
                    setNewQuestion((prev) => ({
                      ...prev,
                      question_text: e.target.value,
                    }))
                  }
                  className="mt-1 block w-full rounded-md border-gray-300 shadow-sm"
                  rows={3}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-sm font-medium text-gray-700">
                  Các lựa chọn
                </label>
                {newQuestion.options.map((opt, idx) => (
                  <div key={opt.label} className="flex gap-2">
                    <div className="w-8 shrink-0 py-2 text-center font-medium">
                      {opt.label}
                    </div>
                    <input
                      type="text"
                      value={opt.text}
                      onChange={(e) => {
                        const newOptions = [...newQuestion.options];
                        newOptions[idx] = { ...opt, text: e.target.value };
                        setNewQuestion((prev) => ({
                          ...prev,
                          options: newOptions,
                        }));
                      }}
                      className="block w-full rounded-md border-gray-300 shadow-sm"
                      placeholder={`Nội dung lựa chọn ${opt.label}`}
                    />
                  </div>
                ))}
              </div>
              {submitError && (
                <div className="text-red-600 text-sm">{submitError}</div>
              )}
              <div className="mt-4 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowAddForm(false)}
                  className="px-4 py-2 bg-gray-200 rounded"
                >
                  Huỷ
                </button>
                <button
                  type="button"
                  onClick={handleAdd}
                  disabled={submitting}
                  className="px-4 py-2 bg-purple-600 text-white rounded"
                >
                  {submitting ? "Đang lưu..." : "Lưu"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Edit modal */}
      {showEditForm && editingQuestion && (
        <div className="fixed inset-0 bg-black bg-opacity-30 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg shadow-lg p-6 max-w-2xl w-full relative">
            <button
              className="absolute top-2 right-2 px-2 py-1 bg-gray-200 rounded hover:bg-gray-300"
              onClick={() => {
                setShowEditForm(false);
                setEditingQuestion(null);
                setEditingError("");
              }}
            >
              Đóng
            </button>
            <h3 className="text-xl font-bold mb-4">Chỉnh sửa câu hỏi</h3>
            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700">
                  Số thứ tự (không sửa)
                </label>
                <input
                  disabled
                  value={editingQuestion.question_number}
                  className="mt-1 block w-full rounded-md border-gray-200 bg-gray-100 shadow-sm"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700">
                  Nội dung câu hỏi
                </label>
                <textarea
                  value={editingQuestion.question_text}
                  onChange={(e) =>
                    setEditingQuestion((prev) => ({
                      ...prev,
                      question_text: e.target.value,
                    }))
                  }
                  className="mt-1 block w-full rounded-md border-gray-300 shadow-sm"
                  rows={3}
                />
              </div>
              <div className="space-y-2">
                <label className="block text-sm font-medium text-gray-700">
                  Các lựa chọn
                </label>
                {editingQuestion.options.map((opt, idx) => (
                  <div key={opt.label} className="flex gap-2">
                    <div className="w-8 shrink-0 py-2 text-center font-medium">
                      {opt.label}
                    </div>
                    <input
                      type="text"
                      value={opt.text}
                      onChange={(e) => {
                        const newOptions = [...editingQuestion.options];
                        newOptions[idx] = { ...opt, text: e.target.value };
                        setEditingQuestion((prev) => ({
                          ...prev,
                          options: newOptions,
                        }));
                      }}
                      className="block w-full rounded-md border-gray-300 shadow-sm"
                    />
                  </div>
                ))}
              </div>
              {editingError && (
                <div className="text-red-600">{editingError}</div>
              )}
              <div className="mt-4 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setShowEditForm(false);
                    setEditingQuestion(null);
                  }}
                  className="px-4 py-2 bg-gray-200 rounded"
                >
                  Huỷ
                </button>
                <button
                  type="button"
                  onClick={handleEditSave}
                  disabled={editingSubmitting}
                  className="px-4 py-2 bg-blue-600 text-white rounded"
                >
                  {editingSubmitting ? "Đang lưu..." : "Lưu"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
