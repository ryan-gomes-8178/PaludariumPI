import { get } from 'svelte/store';
import { Config } from '@keenmate/svelte-adminlte';

const custom = {
  ContactEmail: 'tp@theyosh.nl',
  logged_in: false,
  docker: false,
};

export const getCustomConfig = (extra) => {
  extra = extra || {};
  const settings = {
    ...custom,
    ...window.terrariumPI,
    ...get(Config),
    ...extra,
  };
  Config.set(settings);

  return get(Config);
};
