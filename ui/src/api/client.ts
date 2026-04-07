import axios from 'axios';
import type { AxiosInstance } from 'axios';

export function createApiClient(timeout = 10000): AxiosInstance {
  const instance = axios.create({
    baseURL: '/api/v1',
    timeout,
    paramsSerializer: {
      // FastAPI expects repeated keys for arrays: ?entity_type=a&entity_type=b
      // Axios defaults to brackets: ?entity_type[]=a&entity_type[]=b
      indexes: null,
    },
  });

  instance.interceptors.request.use((config) => {
    // Wizard endpoints don't accept user_role — skip injection for them
    const url = config.url || '';
    if (url.startsWith('/wizard')) return config;

    const role = localStorage.getItem('user_role');
    if (role && config.params) {
      config.params.user_role = role;
    } else if (role) {
      config.params = { user_role: role };
    }
    return config;
  });

  instance.interceptors.response.use(
    (response) => response,
    (error) => {
      if (error.response) {
        return Promise.reject(new Error(error.response.data?.error || error.message));
      }
      return Promise.reject(new Error('Graph API unavailable — is the backend running?'));
    }
  );

  return instance;
}

const client = createApiClient();
export default client;
