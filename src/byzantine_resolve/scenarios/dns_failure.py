"""Simulated Windows DNS troubleshooting scenario."""

from byzantine_resolve.models.enums import (
    InvestigationCategory,
    Severity,
)
from byzantine_resolve.scenarios.diagnostic_action import (
    DiagnosticAction,
)
from byzantine_resolve.scenarios.hypothesis_definition import (
    HypothesisDefinition,
)
from byzantine_resolve.scenarios.scenario_definition import (
    ScenarioDefinition,
)

DNS_FAILURE_SCENARIO = ScenarioDefinition(
    id="dns_failure",
    title="Connected but unable to browse",
    description=(
        "Investigate a Windows workstation that has network "
        "connectivity but cannot resolve website addresses."
    ),
    initial_report=(
        "My computer says it is connected to the network, "
        "but websites will not load. Other employees are "
        "not experiencing the same problem."
    ),
    category=InvestigationCategory.IT_SUPPORT,
    severity=Severity.MEDIUM,
    expected_root_cause_id="incorrect_dns",
    hypotheses=(
        HypothesisDefinition(
            id="invalid_ip",
            title="Invalid IP configuration",
            description=(
                "The workstation lacks a usable IP address or has incorrect basic network settings."
            ),
            contradicting_action_ids=(
                "check_ip",
                "ping_gateway",
                "ping_external",
            ),
        ),
        HypothesisDefinition(
            id="gateway_failure",
            title="Gateway connectivity failure",
            description=("The workstation cannot communicate with its local network gateway."),
            contradicting_action_ids=(
                "ping_gateway",
                "ping_external",
            ),
        ),
        HypothesisDefinition(
            id="external_connectivity_failure",
            title="External IP connectivity failure",
            description=("The workstation cannot reach external IP addresses."),
            contradicting_action_ids=(
                "ping_external",
                "test_alternate_dns",
            ),
        ),
        HypothesisDefinition(
            id="incorrect_dns",
            title="Incorrect DNS server configuration",
            description=("The workstation is configured to use an incorrect DNS resolver."),
            supporting_action_ids=(
                "test_dns",
                "test_alternate_dns",
                "compare_configuration",
            ),
        ),
    ),
    actions=(
        DiagnosticAction(
            id="check_ip",
            title="Inspect network configuration",
            description="Review the workstation's network settings.",
            command="ipconfig /all",
            simulated_output=(
                "Ethernet adapter Ethernet:\n"
                "  DHCP Enabled: Yes\n"
                "  IPv4 Address: 192.168.1.105\n"
                "  Subnet Mask: 255.255.255.0\n"
                "  Default Gateway: 192.168.1.1\n"
                "  DHCP Server: 192.168.1.1\n"
                "  DNS Servers: 192.168.1.250"
            ),
            learning_explanation=(
                "The workstation has an IPv4 address and "
                "gateway. Inspect the configured DNS server "
                "and compare it with the expected settings."
            ),
        ),
        DiagnosticAction(
            id="ping_gateway",
            title="Test local gateway connectivity",
            description="Determine whether the gateway responds.",
            command="ping 192.168.1.1",
            simulated_output=(
                "Reply from 192.168.1.1: bytes=32 time<1ms TTL=64\n"
                "Reply from 192.168.1.1: bytes=32 time<1ms TTL=64\n"
                "Reply from 192.168.1.1: bytes=32 time<1ms TTL=64\n"
                "Reply from 192.168.1.1: bytes=32 time<1ms TTL=64\n"
                "Packets: Sent = 4, Received = 4, Lost = 0 (0% loss)"
            ),
            learning_explanation=(
                "Successful replies establish that the workstation can reach its local gateway."
            ),
            prerequisites=("check_ip",),
        ),
        DiagnosticAction(
            id="ping_external",
            title="Test external IP connectivity",
            description="Check external connectivity without DNS.",
            command="ping 8.8.8.8",
            simulated_output=(
                "Reply from 8.8.8.8: bytes=32 time=24ms TTL=117\n"
                "Reply from 8.8.8.8: bytes=32 time=23ms TTL=117\n"
                "Reply from 8.8.8.8: bytes=32 time=25ms TTL=117\n"
                "Reply from 8.8.8.8: bytes=32 time=24ms TTL=117\n"
                "Packets: Sent = 4, Received = 4, Lost = 0 (0% loss)"
            ),
            learning_explanation=(
                "Successful replies demonstrate external IP "
                "reachability without requiring name resolution. "
                "They do not prove every internet service works."
            ),
            prerequisites=("ping_gateway",),
        ),
        DiagnosticAction(
            id="test_dns",
            title="Test configured DNS resolution",
            description="Query the workstation's configured resolver.",
            command="nslookup example.com",
            simulated_output=(
                "DNS request timed out.\n"
                "    timeout was 2 seconds.\n"
                "Server: UnKnown\n"
                "Address: 192.168.1.250\n\n"
                "DNS request timed out.\n"
                "*** Request to UnKnown timed-out"
            ),
            learning_explanation=(
                "The configured DNS server is not responding. "
                "This indicates a resolver problem but does "
                "not establish why the server is unavailable."
            ),
            prerequisites=("check_ip",),
        ),
        DiagnosticAction(
            id="test_alternate_dns",
            title="Test an alternate DNS resolver",
            description="Compare results using a different resolver.",
            command="nslookup example.com 8.8.8.8",
            simulated_output=(
                "Server: dns.google\n"
                "Address: 8.8.8.8\n\n"
                "Non-authoritative answer:\n"
                "Name: example.com\n"
                "Address: 93.184.215.14"
            ),
            learning_explanation=(
                "Successful resolution through another server "
                "supports a problem with the configured resolver. "
                "An alternate public resolver is not necessarily "
                "an approved permanent enterprise configuration."
            ),
            prerequisites=("test_dns",),
        ),
        DiagnosticAction(
            id="compare_configuration",
            title="Compare approved network settings",
            description=("Review the approved configuration against the affected workstation."),
            command="Review approved network configuration",
            simulated_output=(
                "SIMULATED NETWORK CONFIGURATION RECORD\n"
                "Approved DNS server: 192.168.1.1\n"
                "Affected workstation DNS: 192.168.1.250\n"
                "Configuration match: No\n"
                "Approved DNS resolver health: Operational\n"
                "DNS query through approved resolver: Successful\n"
                "Other workstations: Resolving normally"
            ),
            learning_explanation=(
                "The affected workstation is using a DNS server "
                "that does not match the approved configuration. "
                "The approved resolver is operational. Recommend "
                "restoring the approved DNS settings and retesting."
            ),
            prerequisites=(
                "test_alternate_dns",
                "ping_external",
            ),
        ),
    ),
)
