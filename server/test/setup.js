import { fileURLToPath } from 'node:url';
import { config as loadEnv } from 'dotenv';

loadEnv({ path: fileURLToPath(new URL('../../.env.local', import.meta.url)), override: true });
process.env.MONGODB_URI ??= 'mongodb://localhost:27017/wastewise?replicaSet=rs0&retryWrites=false';
process.env.TEST_MONGODB_URI ??= 'mongodb://localhost:27017/wastewise_test?replicaSet=rs0&retryWrites=false';

process.env.NODE_ENV = 'test';
process.env.JWT_ACCESS_SECRET = 'test-access-secret-at-least-32-characters-long';
process.env.CSRF_SECRET = 'test-csrf-secret-at-least-32-characters-long';
process.env.CLIENT_ORIGIN = 'http://localhost:5173';
