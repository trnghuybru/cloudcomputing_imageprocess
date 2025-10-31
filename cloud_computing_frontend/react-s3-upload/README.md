# React S3 Upload

This project provides a simple React component for uploading files to Amazon S3 using presigned URLs. It supports file selection and drag-and-drop functionality, making it easy to integrate file uploads into your application.

## Features

- Upload files to S3 using presigned URLs
- Drag-and-drop file upload support
- Displays upload progress and status messages
- Easy integration with your existing React application

## Installation

1. Clone the repository:

   ```
   git clone <repository-url>
   ```

2. Navigate to the project directory:

   ```
   cd react-s3-upload
   ```

3. Install the dependencies:

   ```
   npm install
   ```

## Usage

1. Import the `S3FileUpload` component in your application:

   ```javascript
   import S3FileUpload from './components/S3FileUpload';
   ```

2. Render the `S3FileUpload` component in your main application file (e.g., `App.js`):

   ```javascript
   function App() {
       return (
           <div>
               <h1>Upload Files to S3</h1>
               <S3FileUpload />
           </div>
       );
   }
   ```

3. Ensure your backend is set up to provide presigned URLs for S3 uploads.

## Contributing

Contributions are welcome! Please open an issue or submit a pull request for any improvements or bug fixes.

## License

This project is licensed under the MIT License. See the LICENSE file for more details.