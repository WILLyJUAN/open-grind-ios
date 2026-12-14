<script lang="ts">
	import { getLocale } from "#lib/i18n/index.ts";
	import PreferenceSwitchSetting from "../PreferenceSwitchSetting.svelte";

	const copy = {
		en: ["Confirm quick block", "Ask before blocking someone from the chat header."],
		es: ["Confirmar bloqueo rápido", "Pedir confirmación antes de bloquear desde el chat."],
		ru: ["Подтверждать быструю блокировку", "Спрашивать перед блокировкой из шапки чата."],
	} as const;
	const label = $derived(copy[getLocale().toLowerCase().startsWith("ru") ? "ru" : getLocale().toLowerCase().startsWith("es") ? "es" : "en"]);
</script>

<PreferenceSwitchSetting id="confirm-quick-block" preference="confirmQuickBlock"
	title={label[0]} description={label[1]} />
