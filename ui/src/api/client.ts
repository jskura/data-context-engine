import axios from 'axios';

const client = axios.create({
  baseURL: '/api/v1',
  timeout: 10000,
});

client.interceptors.request.use((config) => {
  const role = localStorage.getItem('user_role');
  if (role && config.params) {
    config.params.user_role = role;
  } else if (role) {
    config.params = { user_role: role };
  }
  return config;
});

client.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response) {
      return Promise.reject(new Error(error.response.data?.error || error.message));
    }
    return Promise.reject(new Error('Graph API unavailable at localhost:8000'));
  }
);

export default client;
