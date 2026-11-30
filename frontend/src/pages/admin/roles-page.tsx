import { useState } from 'react';
import { errorText } from '@/pages/cases/case-shared';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Helmet } from 'react-helmet-async';
import { toast } from 'sonner';
import { api } from '@/lib/api';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Checkbox } from '@/components/ui/checkbox';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { DataCard } from '@/components/data-card';
import { FormModal } from '@/components/shared/modals';
import { PageHeader } from '@/components/shared/page-header';
import { ErrorState, LoadingState } from '@/components/states';

type Role = {
  id: number;
  name: string;
  description: string;
  permissions: string[];
  active: boolean;
  is_system: boolean;
  user_count: number;
};
type Permission = {
  code: string;
  label: string;
  group: string;
  grant_only: boolean;
};

function EditRoleDialog({
  role,
  catalogue,
  onOpenChange,
}: {
  role: Role;
  catalogue: Permission[];
  onOpenChange: (open: boolean) => void;
}) {
  const qc = useQueryClient();
  const [chosen, setChosen] = useState(new Set(role.permissions));
  const [error, setError] = useState('');
  const save = useMutation({
    mutationFn: () =>
      api(`/identity/roles/${role.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ permissions: [...chosen] }),
      }),
    onSuccess: () => {
      toast.success('Role saved.');
      void qc.invalidateQueries({ queryKey: ['roles-admin'] });
      onOpenChange(false);
    },
    onError: (e) => setError(errorText(e)),
  });
  const groups = new Map<string, Permission[]>();
  for (const p of catalogue.filter((p) => !p.grant_only)) {
    groups.set(p.group, [...(groups.get(p.group) ?? []), p]);
  }
  const toggle = (code: string, on: boolean) =>
    setChosen((s) => {
      const next = new Set(s);
      if (on) next.add(code);
      else next.delete(code);
      return next;
    });
  return (
    <FormModal
      open
      onOpenChange={onOpenChange}
      title={`Edit role: ${role.name}`}
      description="Tick what people with this role may do. Restricted permissions are not listed here; give those under Access grants."
      submitLabel="Save role"
      pending={save.isPending}
      error={error}
      onSubmit={() => {
        setError('');
        save.mutate();
      }}
    >
      <div className="max-h-96 space-y-4 overflow-y-auto pe-2">
        {[...groups.entries()].map(([group, items]) => (
          <fieldset key={group} className="space-y-2">
            <legend className="text-sm font-medium">{group}</legend>
            {items.map((p) => (
              <label key={p.code} className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={chosen.has(p.code)}
                  onCheckedChange={(v) => toggle(p.code, v === true)}
                  aria-label={p.label}
                />
                {p.label}
              </label>
            ))}
          </fieldset>
        ))}
      </div>
    </FormModal>
  );
}

export function RolesPage() {
  const [editing, setEditing] = useState<Role | null>(null);
  const roles = useQuery({
    queryKey: ['roles-admin'],
    queryFn: () => api<Role[]>('/identity/roles'),
  });
  const catalogue = useQuery({
    queryKey: ['permission-catalogue'],
    queryFn: () => api<Permission[]>('/identity/permissions'),
  });
  const failed = roles.isError || catalogue.isError;

  return (
    <>
      <Helmet>
        <title>Roles</title>
      </Helmet>
      <PageHeader
        crumbs={[
          { label: 'Administration', to: '/administration' },
          { label: 'Roles' },
        ]}
        title="Roles"
        description="What each role may do. Give a role to people under Staff accounts."
      />
      {roles.isLoading || catalogue.isLoading ? (
        <LoadingState />
      ) : failed || !roles.data || !catalogue.data ? (
        <ErrorState
          error={roles.error ?? catalogue.error}
          onRetry={() => {
            void roles.refetch();
            void catalogue.refetch();
          }}
        />
      ) : (
        <DataCard title="Roles">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Role</TableHead>
                <TableHead>People</TableHead>
                <TableHead>Permissions</TableHead>
                <TableHead>Status</TableHead>
                <TableHead />
              </TableRow>
            </TableHeader>
            <TableBody>
              {roles.data.map((r) => (
                <TableRow key={r.id}>
                  <TableCell>
                    {r.name}
                    <div className="text-xs text-muted-foreground">
                      {r.description}
                    </div>
                  </TableCell>
                  <TableCell>{r.user_count}</TableCell>
                  <TableCell>{r.permissions.length}</TableCell>
                  <TableCell>
                    <Badge variant={r.active ? 'success' : 'secondary'}>
                      {r.active ? 'Active' : 'Off'}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-end">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => setEditing(r)}
                    >
                      Edit permissions
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </DataCard>
      )}
      {editing && catalogue.data && (
        <EditRoleDialog
          role={editing}
          catalogue={catalogue.data}
          onOpenChange={() => setEditing(null)}
        />
      )}
    </>
  );
}
