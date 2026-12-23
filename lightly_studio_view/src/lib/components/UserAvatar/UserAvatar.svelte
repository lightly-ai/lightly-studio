<script lang="ts">
    import * as Popover from '#lib/components/ui/popover/index.ts';
    import { Button } from '#lib/components/index.ts';
    import KeyRound from '@lucide/svelte/icons/key-round';
    import LogOut from '@lucide/svelte/icons/log-out';
    import Users from '@lucide/svelte/icons/users';
    import { cn } from '#lib/utils/shadcn.ts';
    import { useLogout } from '#lib/hooks/useLogout/useLogout.ts';
    import { Separator } from '../ui/separator';
    import { hasMinimumRole } from '#lib/hooks/useAuth/hasMinimumRole.ts';
    import type { Role } from '#lib/hooks/useAuth/getLightlyEnterpriseSession/getLightlyEnterpriseSession.ts';

    const { logout } = useLogout();

    interface Props {
        user: {
            username: string;
            email: string;
            role: Role;
        };
    }

    let { user }: Props = $props();

    // TODO: Use name initials when names become available
    // For now, use first letter of username
    const initial = $derived(user.username[0]?.toUpperCase() ?? '?');
</script>

<Popover.Root>
    <Popover.Trigger>
        {#snippet child({ props })}
            <button
                {...props}
                type="button"
                class={cn(
                    'flex size-10 items-center justify-center rounded-full bg-primary text-primary-foreground transition-colors hover:bg-primary/90',
                    'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2'
                )}
                title={user.username}
            >
                <span class="text-sm font-semibold">{initial}</span>
            </button>
        {/snippet}
    </Popover.Trigger>

    <Popover.Content class="w-64" align="end">
        <div class="flex flex-col gap-3">
            <div class="flex items-center gap-3">
                <div
                    class="flex size-12 items-center justify-center rounded-full bg-primary text-primary-foreground"
                >
                    <span class="text-base font-semibold">{initial}</span>
                </div>
                <div class="flex-1 space-y-1">
                    <p class="text-sm font-medium leading-none">Signed in as</p>
                    <p class="text-sm text-muted-foreground">{user.username}</p>
                </div>
            </div>
            {#if hasMinimumRole(user?.role, 'admin')}
                <Button
                    variant="ghost"
                    buttonProps={{ class: 'w-full justify-start gap-2', href: '/workspace/users' }}
                >
                    <Users class="size-4" />
                    Users
                </Button>
            {/if}
            {#if hasMinimumRole(user?.role, 'editor')}
                <Button
                    variant="ghost"
                    buttonProps={{
                        class: 'w-full justify-start gap-2',
                        href: '/workspace/api-keys'
                    }}
                >
                    <KeyRound class="size-4" />
                    API keys
                </Button>
            {/if}
            <Separator />
            <Button
                variant="outline"
                buttonProps={{ class: 'w-full justify-start gap-2', onclick: logout }}
            >
                <LogOut class="size-4" />
                <span>Sign out</span>
            </Button>
        </div>
    </Popover.Content>
</Popover.Root>
