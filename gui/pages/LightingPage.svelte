<script>
  import { isAuthenticated } from '../stores/authentication';
  import Lighting from './Lighting.svelte';
</script>

{#key $isAuthenticated}
  <Lighting guest="{!$isAuthenticated}" />
{/key}
