import React, { useState } from 'react';
import api from '../config/axios';
import './ResumeUploadPage.css';

const ResumeUploadPage = () => {
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState('');

  const onFileChange = (e) => {
    const selected = e.target.files[0];
    if (selected && selected.type !== 'application/x-zip-compressed' && !selected.name.endsWith('.zip')) {
      setMessage('Please select a .zip file');
      setFile(null);
      return;
    }
    setMessage('');
    setFile(selected);
  };

  const onSubmit = async (e) => {
    e.preventDefault();
    if (!file) {
      setMessage('No file selected');
      return;
    }

    const formData = new FormData();
    formData.append('file', file);

    try {
      setUploading(true);
      setMessage('Uploading...');
      await api.post('/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      setMessage('Upload successful');
      setFile(null);
      e.target.reset && e.target.reset();
    } catch (err) {
      console.error(err);
      setMessage(err.response?.data?.message || 'Upload failed');
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="upload-root">
      <div className="upload-card">
        <h2>Upload Resumes for analysis</h2>
        <p className="upload-desc">Provide a single .zip file of all the resumes</p>

        <form className="upload-form" onSubmit={onSubmit}>
          <label className="file-input-label">
            <input type="file" accept=".zip" onChange={onFileChange} />
            <span className="file-input-text">Choose ZIP file</span>
          </label>

          {file && <div className="file-info">Selected: {file.name}</div>}

          <button className="upload-btn" type="submit" disabled={uploading}>
            {uploading ? 'Uploading...' : 'Upload'}
          </button>
        </form>

        {message && <div className="upload-message">{message}</div>}
      </div>
    </div>
  );
};

export default ResumeUploadPage;
