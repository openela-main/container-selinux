%global debug_package %{nil}

# container-selinux stuff (prefix with ds_ for version/release etc.)
# Some bits borrowed from the openstack-selinux package
%global moduletype services
%global modulenames container

# Usage: _format var format
# Expand 'modulenames' into various formats as needed
# Format must contain '$x' somewhere to do anything useful
%global _format() export %1=""; for x in %{modulenames}; do %1+=%2; %1+=" "; done;

# RHEL < 10 and Fedora < 40 use file context entries in /var/run
%if %{defined rhel} && 0%{?rhel} < 10 || %{defined fedora} && 0%{?fedora} < 40
%define legacy_var_run 1
%endif

# https://github.com/containers/container-selinux/issues/203
%if %{!defined fedora} && %{!defined rhel} || %{defined rhel} && 0%{?rhel} <= 9
%define no_user_namespace 1
%endif

# https://redhat.atlassian.net/browse/RHEL-151636
# RHEL <= 9 and Fedora <= 43 have older policydb versions
%if (%{defined rhel} && 0%{?rhel} <= 9) || (%{defined fedora} && 0%{?fedora} <= 43)
%define old_policydb 1
%endif

# set copr_build is more intuitive than copr_username
%if %{defined copr_username} && "%{copr_username}" == "rhcontainerbot" && "%{copr_projectname}" == "podman-next"
%define next_build 1
%endif

Name: container-selinux
# Set different Epoch for rhcontainerbot/podman-next copr build
%if %{defined next_build}
Epoch: 102
%else
Epoch: 4
%endif
# Keep Version in upstream specfile at 0. It will be automatically set
# to the correct value by Packit for copr and koji builds.
# IGNORE this comment if you're looking at it in dist-git.
Version: 2.250.0
Release: 1%{?dist}
License: GPL-2.0-only
URL: https://github.com/containers/%{name}
Summary: SELinux policies for container runtimes
Source0: %{url}/archive/v%{version}.tar.gz
BuildArch: noarch
BuildRequires: make
BuildRequires: git-core
BuildRequires: pkgconfig(systemd)
BuildRequires: selinux-policy >= %_selinux_policy_version
BuildRequires: selinux-policy-devel >= %_selinux_policy_version
# RE: rhbz#1195804 - ensure min NVR for selinux-policy
Requires: selinux-policy >= %_selinux_policy_version
Requires(post): selinux-policy-base >= %_selinux_policy_version
Requires(post): selinux-policy-any >= %_selinux_policy_version
Recommends: selinux-policy-targeted >= %_selinux_policy_version
%if %{defined old_policydb}
Requires(post): policycoreutils
%else
Requires(post): policycoreutils >= 3.10
%endif
Requires(post): libselinux-utils
Requires(post): sed
Obsoletes: %{name} <= 2:1.12.5-13
Obsoletes: docker-selinux <= 2:1.12.4-28
Provides: docker-selinux = %{?epoch:%{epoch}:}%{version}-%{release}
Conflicts: udica < 0.2.6-1
Conflicts: k3s-selinux <= 0.4-1

%description
SELinux policy modules for use with container runtimes.

%prep
%autosetup -Sgit %{name}-%{version}

sed -i 's/^man: install-policy/man:/' Makefile
sed -i 's/^install: man/install:/' Makefile

%if %{defined no_user_namespace}
sed -i '/user_namespace/d' container.te
%endif

%if %{defined legacy_var_run}
sed -i 's|^/run/|/var/run/|' container.fc
%endif

%build
make

%install
# install policy modules
%_format MODULES $x.pp.bz2
%{__make} DATADIR=%{buildroot}%{_datadir} SYSCONFDIR=%{buildroot}%{_sysconfdir} install install.udica-templates install.selinux-user

%pre
%selinux_relabel_pre

%post
# Install all modules in a single transaction
if [ $1 -eq 1 ]; then
   %{_sbindir}/setsebool -P -N virt_use_nfs=1 virt_sandbox_use_all_caps=1
fi
%_format MODULES %{_datadir}/selinux/packages/$x.pp.bz2
. %{_sysconfdir}/selinux/config
%{_sbindir}/semodule -n -s ${SELINUXTYPE} -r container 2> /dev/null
%{_sbindir}/semodule -n -s ${SELINUXTYPE} -d docker 2> /dev/null
%{_sbindir}/semodule -n -s ${SELINUXTYPE} -d gear 2> /dev/null
%selinux_modules_install -s ${SELINUXTYPE} $MODULES
sed -e "\|container_file_t|h; \${x;s|container_file_t||;{g;t};a\\" -e "container_file_t" -e "}" -i /etc/selinux/${SELINUXTYPE}/contexts/customizable_types
matchpathcon -qV %{_sharedstatedir}/containers || restorecon -R %{_sharedstatedir}/containers &> /dev/null || :

%postun
if [ $1 -eq 0 ]; then
   %selinux_modules_uninstall %{modulenames} docker
fi

%posttrans
%selinux_relabel_post

#define license tag if not already defined
%{!?_licensedir:%global license %doc}

# Empty placeholder check to silence rpmlint
%check

%files
%doc README.md
%{_datadir}/selinux/*
%dir %{_datadir}/containers/selinux
%{_datadir}/containers/selinux/contexts
%dir %{_datadir}/udica
%dir %{_datadir}/udica/templates/
%{_datadir}/udica/templates/*
# Ref: https://bugzilla.redhat.com/show_bug.cgi?id=2209120
%{_mandir}/man8/container_selinux.8.gz
%{_sysconfdir}/selinux/targeted/contexts/users/container_u
%ghost %verify(not mode) %{_selinux_store_path}/targeted/active/modules/200/%{modulenames}
%ghost %verify(not mode) %{_selinux_store_path}/mls/active/modules/200/%{modulenames}

%triggerpostun -- container-selinux < 2:2.162.1-3
if %{_sbindir}/selinuxenabled ; then
    echo "Fixing Rootless SELinux labels in homedir"
    %{_sbindir}/restorecon -R /home/*/.local/share/containers/storage/overlay*  2> /dev/null
fi

%changelog
* Fri Jul 17 2026 Jindrich Novy <jnovy@redhat.com> - 4:2.250.0-1
- update to https://github.com/containers/container-selinux/releases/tag/v2.250.0
- Resolves: RHEL-212010

* Mon Jun 01 2026 Jindrich Novy <jnovy@redhat.com> - 4:2.249.0-1
- update to 2.249.0
- Resolves: RHEL-180807

* Fri May 15 2026 Jindrich Novy <jnovy@redhat.com> - 2.248.0-1
- update to 2.248.0
- Resolves: RHEL-168686
* Thu Apr 23 2026 Jindrich Novy <jnovy@redhat.com> - 4:2.247.0-1
- update to https://github.com/containers/container-selinux/releases/tag/v2.247.0
- Resolves: RHEL-135340

* Thu Feb 19 2026 Jindrich Novy <jnovy@redhat.com> - 4:2.246.0-1
- update to https://github.com/containers/container-selinux/releases/tag/v2.246.0
- Resolves: RHEL-143694

* Tue Feb 03 2026 Jindrich Novy <jnovy@redhat.com> - 4:2.245.0-1
- update to https://github.com/containers/container-selinux/releases/tag/v2.245.0
- Related: RHEL-122178

* Thu Dec 11 2025 Jindrich Novy <jnovy@redhat.com> - 4:2.244.0-1
- update to https://github.com/containers/container-selinux/releases/tag/v2.244.0
- Resolves: RHEL-111947

* Fri Sep 12 2025 Jindrich Novy <jnovy@redhat.com> - 4:2.242.0-1
- update to https://github.com/containers/container-selinux/releases/tag/v2.242.0
- Related: RHEL-111917

* Fri Aug 29 2025 Jindrich Novy <jnovy@redhat.com> - 4:2.241.0-1
- update to https://github.com/containers/container-selinux/releases/tag/v2.241.0
- Resolves: RHEL-111947

* Mon Aug 11 2025 Jindrich Novy <jnovy@redhat.com> - 4:2.240.0-1
- update to https://github.com/containers/container-selinux/releases/tag/v2.240.0
- Related: RHEL-80817

* Mon Jul 14 2025 Jindrich Novy <jnovy@redhat.com> - 4:2.239.0-1
- update to https://github.com/containers/container-selinux/releases/tag/v2.239.0
- Related: RHEL-80817

* Mon Jun 02 2025 Jindrich Novy <jnovy@redhat.com> - 4:2.238.0-1
- update to https://github.com/containers/container-selinux/releases/tag/v2.238.0
- Related: RHEL-80817

* Wed Apr 30 2025 Jindrich Novy <jnovy@redhat.com> - 4:2.237.0-1
- update to https://github.com/containers/container-selinux/releases/tag/v2.237.0
- Resolves: RHEL-85671

* Fri Mar 14 2025 Jindrich Novy <jnovy@redhat.com> - 4:2.236.0-1
- update to https://github.com/containers/container-selinux/releases/tag/v2.236.0
- Resolves: RHEL-80476

* Tue Mar 04 2025 Lokesh Mandvekar <lsm5@redhat.com> - 4:2.235.0-2
- fetch TMT tests and plan from upstream
- Resolves: RHEL-80817

* Mon Feb 24 2025 Jindrich Novy <jnovy@redhat.com> - 4:2.235.0-1
- update to https://github.com/containers/container-selinux/releases/tag/v2.235.0
- Resolves: RHEL-80476
