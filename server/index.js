import mongoose from 'mongoose';
import { config } from './src/config.js';
import { createApp } from './src/app.js';
import * as models from './src/models/index.js';

const app = createApp();
let databasePromise;

/** Connect to MongoDB once per instance and make sure the indexes exist. */
async function ensureDatabase() {
  if (mongoose.connection.readyState === 1) return;
  databasePromise ??= mongoose.connect(config.MONGODB_URI, { serverSelectionTimeoutMS: 10000 })
    .then(() => Promise.all(Object.values(models).map(model => model.createIndexes())))
    .catch(error => {
      databasePromise = null;
      throw error;
    });
  await databasePromise;
}

export default async function handler(req, res) {
  try {
    await ensureDatabase();
    // Vercel rewrites requests through the function entrypoint. Restore the
    // original Express path before dispatching the request.
    if (req.url.startsWith('/index.js')) {
      req.url = req.url.slice('/index.js'.length) || '/';
      req.originalUrl = req.url;
      req._parsedUrl = undefined;
      req._parsedOriginalUrl = undefined;
    }
    return app(req, res);
  } catch (error) {
    console.error(`Could not connect to MongoDB (${error.name}).`);
    return res.status(503).json({ error: { code: 'DATABASE_UNAVAILABLE', message: 'The database is temporarily unavailable.' } });
  }
}
