import React, { useState } from "react";
import axios from "axios";

const PRESIGN_API =
  "https://ltf77th9x3.execute-api.ap-northeast-1.amazonaws.com/presign";

const S3FileUpload = () => {
  const [file, setFile] = useState(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [statusMessage, setStatusMessage] = useState("");
  const [uploadedFileUrl, setUploadedFileUrl] = useState("");
  const [s3Key, setS3Key] = useState("");

  const handleFileChange = (event) => {
    setFile(event.target.files[0]);
    setUploadProgress(0);
    setStatusMessage("");
    setUploadedFileUrl("");
    setS3Key("");
  };

  const handleUpload = async () => {
    if (!file) {
      setStatusMessage("Please select a file to upload.");
      return;
    }

    try {
      setStatusMessage("Requesting presigned URL...");
      // Lấy presigned URL từ backend
      const presignResp = await axios.post(
        PRESIGN_API,
        {
          content_type: file.type,
          folder: "uploads",
        },
        {
          headers: { "Content-Type": "application/json" },
        }
      );

      const { upload_url, key, content_type } = presignResp.data;
      setS3Key(key);

      setStatusMessage("Uploading to S3...");
      // Upload file lên S3 bằng PUT
      await axios.put(upload_url, file, {
        headers: { "Content-Type": content_type },
        onUploadProgress: (progressEvent) => {
          const percentCompleted = Math.round(
            (progressEvent.loaded * 100) / progressEvent.total
          );
          setUploadProgress(percentCompleted);
        },
      });

      setUploadedFileUrl(upload_url.split("?")[0]);
      setStatusMessage("File uploaded successfully!");
    } catch (error) {
      setStatusMessage("Error uploading file: " + error.message);
    }
  };

  const handleDragOver = (event) => {
    event.preventDefault();
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setFile(event.dataTransfer.files[0]);
    setUploadProgress(0);
    setStatusMessage("");
    setUploadedFileUrl("");
    setS3Key("");
  };

  return (
    <div>
      <h2>S3 File Upload</h2>
      <input type="file" accept="image/*" onChange={handleFileChange} />
      <div
        onDragOver={handleDragOver}
        onDrop={handleDrop}
        style={{ border: "2px dashed #ccc", padding: "20px", margin: "20px 0" }}
      >
        Drag and drop your file here
      </div>
      <button onClick={handleUpload}>Upload</button>
      {uploadProgress > 0 && <div>Upload Progress: {uploadProgress}%</div>}
      {statusMessage && <div>{statusMessage}</div>}
      {s3Key && <div>S3 Key: {s3Key}</div>}
      {uploadedFileUrl && (
        <div>
          Uploaded File URL:{" "}
          <a href={uploadedFileUrl} target="_blank" rel="noopener noreferrer">
            {uploadedFileUrl}
          </a>
        </div>
      )}
    </div>
  );
};

export default S3FileUpload;
