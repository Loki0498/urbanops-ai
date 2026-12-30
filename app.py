import sqlite3
import re
from datetime import date

import pandas as pd
import plotly.express as px
import streamlit as st

from utils.database import initialise_database
from utils.records import (
    add_project,
    add_quotation,
    add_rfq,
    add_site,
    add_site_log,
    add_vendor,
    delete_project,
    delete_quotation,
    load_projects,
    load_quotations,
    load_rfqs,
    load_site_logs,
    load_sites,
    load_vendors,
    set_rating_verification,
    set_vendor_status,
)

from modules.procurement_data import get_available_rfqs, get_rfq_context
from modules.ai_assistant import (
    generate_procurement_answer,
    validate_quotation_references,
    without_images,
)
from modules.document_processing import (
    extract_project_information,
    has_readable_text,
    read_pdf,
)
from modules.analysis import (
    latest_site_logs,
    rank_quotations,
    summarise_rfqs,
    summarise_vendors,
)
from modules.pdf_extraction import read_vendor_quotations
from modules.procurement_risk import (
    analyze_procurement_risks,
    calculate_procurement_risk_score,
)
from modules.reports import (
    generate_ai_procurement_report_pdf,
    generate_procurement_decision_report_pdf,
)
from modules.verification import failed_claims, run_all_checks
# ---------------------------------
# PAGE CONFIGURATION
# ---------------------------------

st.set_page_config(
    page_title="UrbanOps AI",
    page_icon="🏗️",
    layout="wide"
)

database_warnings = initialise_database()

# ---------------------------------
# APPLICATION HEADER
# ---------------------------------

st.title("🏗️ UrbanOps AI")
st.subheader(
    "Urban Development, Real Estate & Site Operations Intelligence"
)

st.caption(
    "A project management and procurement intelligence platform."
)

st.divider()


# ---------------------------------
# SIDEBAR NAVIGATION
# ---------------------------------

st.sidebar.title("UrbanOps Navigation")

page = st.sidebar.radio(
    "Choose a section",
    [
        "Dashboard",
        "Register Project",
        "Project Records",
        "Register Site",
        "Site Records",
        "Site Activity",
        "Progress Dashboard",
        "Register Vendor",
        "Vendor Records",
        "Create RFQ",
        "RFQ Records",
        "Enter Vendor Quotation",
        "Quotation Records",
        "Quotation Comparison",
        "Procurement Insights",
        "Procurement Recommendation",
        "Procurement AI Assistant",
        "Document Intelligence"
    ]
)


# ---------------------------------
# LOAD PROJECT DATA
# ---------------------------------

for database_warning in database_warnings:
    st.sidebar.warning(f"{database_warning} Review these records. Nothing was deleted.")

projects = load_projects()


# ---------------------------------
# DASHBOARD
# ---------------------------------

if page == "Dashboard":

    st.header("Management Dashboard")

    total_projects = len(projects)

    total_budget = (
        projects["approved_budget"].sum()
        if not projects.empty else 0
    )

    active_projects = (
        len(projects[projects["status"] == "In Progress"])
        if not projects.empty else 0
    )

    planning_projects = (
        len(projects[projects["status"] == "Planning"])
        if not projects.empty else 0
    )

    # Two rows, so that a large budget is not cut off on a small screen.
    col1, col2 = st.columns(2)
    col3, col4 = st.columns(2)

    col1.metric("Total Projects", total_projects)

    col2.metric(
        "Total Approved Budget",
        f"₹{total_budget:,.0f}"
    )

    col3.metric("In Progress", active_projects)

    col4.metric("In Planning", planning_projects)

    st.divider()

    if not projects.empty:

        st.subheader("Project Budget Overview")

        chart = px.bar(
            projects,
            x="project_name",
            y="approved_budget",
            color="status",
            title="Approved Budget by Project",
            labels={
                "project_name": "Project",
                "approved_budget": "Budget (₹)"
            }
        )

        st.plotly_chart(chart, width="stretch")

        st.subheader("Recent Projects")

        st.dataframe(
            projects[
                [
                    "project_name",
                    "location",
                    "project_type",
                    "approved_budget",
                    "status"
                ]
            ],
            width="stretch",
            hide_index=True
        )

    else:
        st.info(
            "No projects registered yet. "
            "Go to Register Project to add your first project."
        )


# ---------------------------------
# REGISTER PROJECT
# ---------------------------------

elif page == "Register Project":

    st.header("Register a New Project")

    with st.form("project_registration"):

        project_name = st.text_input(
            "Project Name",
            placeholder="Example: Pune Smart Infrastructure Project"
        )

        location = st.text_input(
            "Project Location",
            placeholder="Example: Pune, Maharashtra"
        )

        project_type = st.selectbox(
            "Project Type",
            [
                "Urban Infrastructure",
                "Residential Development",
                "Commercial Development",
                "Road Development",
                "Water Management",
                "Public Facilities",
                "Other"
            ]
        )

        approved_budget = st.number_input(
            "Approved Budget (₹)",
            min_value=1.0,
            max_value=1e14,
            value=1000000.0,
            step=100000.0
        )

        status = st.selectbox(
            "Project Status",
            [
                "Planning",
                "In Progress",
                "On Hold",
                "Completed"
            ]
        )

        start_date = st.date_input("Project Start Date")

        end_date = st.date_input("Expected End Date")

        submitted = st.form_submit_button(
            "Save Project",
            width="stretch"
        )

        if submitted:

            if not project_name.strip():
                st.error("Please enter a project name.")

            elif not location.strip():
                st.error("Please enter the project location.")

            elif approved_budget <= 0:
                st.error("Project budget must be greater than zero.")

            elif end_date < start_date:
                st.error(
                    "Expected end date cannot be earlier "
                    "than the start date."
                )

            else:
                if add_project(
                    project_name.strip(),
                    location.strip(),
                    project_type,
                    approved_budget,
                    status,
                    start_date,
                    end_date
                ):
                    st.success(
                        f"Project '{project_name.strip()}' "
                        "registered successfully!"
                    )
                else:
                    st.warning(
                        "A project with this name and location "
                        "already exists. Please check Project Records."
                    )

# ---------------------------------
# PROJECT RECORDS
# ---------------------------------
elif page == "Project Records":
    st.header("All Registered Projects")

    if projects.empty:
        st.info("No project records are available yet.")
    else:
        st.dataframe(projects, width="stretch", hide_index=True)
        st.caption(f"Total records: {len(projects)}")

        st.divider()
        st.subheader("Delete a Project")

        project_options = projects["project_id"].tolist()

        selected_id = st.selectbox(
            "Select the project to delete",
            project_options,
            format_func=lambda x: (
                f"ID {x} - "
                f"{projects.loc[projects['project_id'] == x, 'project_name'].iloc[0]}"
            )
        )

        confirm_delete = st.checkbox(
            "I confirm that I want to delete this project."
        )

        if st.button("Delete Selected Project", type="primary"):
            if confirm_delete:
                deleted = delete_project(selected_id)

                if deleted:
                    st.success(
                        f"Project ID {selected_id} deleted successfully."
                    )
                    st.rerun()
                else:
                    st.error(
                        "This project has linked sites, RFQs or expenses. "
                        "Deletion was blocked to protect related records. "
                        "No data was deleted."
                    )
            else:
                st.warning("Please confirm before deleting.")

# ---------------------------------
# REGISTER SITE
# ---------------------------------

elif page == "Register Site":

    st.header("Register a New Site")

    if projects.empty:
        st.warning("Please register a project before adding a site.")

    else:
        project_options = projects["project_id"].tolist()

        with st.form("site_registration"):

            selected_project = st.selectbox(
                "Select Project",
                project_options,
                format_func=lambda x: (
                    f"{x} - "
                    f"{projects.loc[projects['project_id'] == x, 'project_name'].iloc[0]}"
                )
            )

            site_name = st.text_input(
                "Site Name",
                placeholder="Example: Pune Phase 1 Construction Site"
            )

            address = st.text_area("Site Address")

            site_manager = st.text_input("Site Manager")

            status = st.selectbox(
                "Site Status",
                ["Planning", "Active", "On Hold", "Completed"]
            )

            start_date = st.date_input("Site Start Date")

            expected_end_date = st.date_input(
                "Expected Completion Date"
            )

            submitted = st.form_submit_button(
                "Save Site",
                width="stretch"
            )

            if submitted:

                if not site_name.strip():
                    st.error("Please enter a site name.")

                elif not address.strip():
                    st.error("Please enter the site address.")

                elif not site_manager.strip():
                    st.error("Please enter the site manager's name.")

                elif expected_end_date < start_date:
                    st.error(
                        "Completion date cannot be earlier "
                        "than start date."
                    )

                else:
                    if add_site(
                        selected_project,
                        site_name.strip(),
                        address.strip(),
                        site_manager.strip(),
                        status,
                        start_date,
                        expected_end_date
                    ):
                        st.success(
                            f"Site '{site_name.strip()}' "
                            "registered successfully!"
                        )
                    else:
                        st.warning(
                            "A site with this name already exists "
                            "under the selected project."
                        )

# ---------------------------------
# SITE RECORDS
# ---------------------------------

elif page == "Site Records":

    st.header("All Registered Sites")

    sites = load_sites()

    if sites.empty:
        st.info("No site records available yet.")

    else:
        st.subheader("Site Information")

        st.dataframe(
            sites[
                [
                    "site_id",
                    "project_name",
                    "site_name",
                    "address",
                    "site_manager",
                    "status",
                    "start_date",
                    "expected_end_date"
                ]
            ],
            width="stretch",
            hide_index=True
        )

        st.caption(f"Total registered sites: {len(sites)}")


# ---------------------------------
# SITE ACTIVITY
# ---------------------------------

elif page == "Site Activity":

    st.header("Site Activity & Progress Tracking")

    sites = load_sites()

    if sites.empty:
        st.warning("Please register a site before recording activities.")

    else:
        st.subheader("Record Daily Site Activity")

        with st.form("site_activity_form"):

            selected_site = st.selectbox(
                "Select Site",
                sites["site_id"].tolist(),
                format_func=lambda x: (
                    f"{x} - "
                    f"{sites.loc[sites['site_id'] == x, 'site_name'].iloc[0]}"
                )
            )

            log_date = st.date_input("Activity Date")

            activity = st.text_area(
                "Activity Description",
                placeholder="Example: Foundation excavation and concrete work"
            )

            workers = st.number_input(
                "Number of Workers",
                min_value=0,
                max_value=100000,
                value=10,
                step=1
            )

            planned_progress = st.number_input(
                "Planned Progress (%)",
                min_value=0.0,
                max_value=100.0,
                value=50.0,
                step=5.0
            )

            actual_progress = st.number_input(
                "Actual Progress (%)",
                min_value=0.0,
                max_value=100.0,
                value=45.0,
                step=5.0
            )

            delay_days = st.number_input(
                "Delay (Days)",
                min_value=0,
                max_value=36500,
                value=0,
                step=1
            )

            safety_observation = st.text_area(
                "Safety Observations",
                placeholder="Example: Safety helmets and reflective jackets verified."
            )

            submitted = st.form_submit_button(
                "Save Site Activity",
                width="stretch"
            )

            if submitted:

                if not activity.strip():
                    st.error("Please enter an activity description.")

                elif log_date > date.today():
                    st.error("Activity date cannot be in the future.")

                else:
                    add_site_log(
                        selected_site,
                        log_date,
                        activity.strip(),
                        workers,
                        planned_progress,
                        actual_progress,
                        delay_days,
                        safety_observation.strip()
                    )

                    st.success("Site activity recorded successfully!")


# ---------------------------------
# PROGRESS DASHBOARD
# ---------------------------------

elif page == "Progress Dashboard":

    st.header("Site Progress Dashboard")

    logs = load_site_logs()

    if logs.empty:
        st.info("No site activity records available yet.")

    else:
        # Progress figures are cumulative, so only the newest record of
        # each site describes where that site is now.
        current = latest_site_logs(logs)
        avg_planned = current["planned_progress"].mean()
        avg_actual = current["actual_progress"].mean()
        progress_gap = avg_planned - avg_actual

        col1, col2, col3 = st.columns(3)
        col1.metric("Activity Records", len(logs))
        col2.metric(
            "Worker-days Recorded",
            int(logs["workers"].sum()),
            help="Workers added up over every activity record."
        )
        col3.metric(
            "Largest Current Delay",
            f"{int(current['delay_days'].fillna(0).max())} days"
        )

        col4, col5, col6 = st.columns(3)
        col4.metric("Average Planned Progress", f"{avg_planned:.1f}%")
        col5.metric("Average Actual Progress", f"{avg_actual:.1f}%")
        if round(progress_gap, 1) == 0:
            col6.metric("Progress Gap", "On plan")
        else:
            # A negative delta is shown in red, so "behind plan" is red.
            col6.metric(
                "Progress Gap",
                f"{abs(progress_gap):.1f} points "
                f"{'behind' if progress_gap > 0 else 'ahead'}",
                delta=f"{-progress_gap:.1f} points"
            )
        st.caption("Averages use the latest record of each site.")

        st.divider()

        # Planned vs actual chart
        st.subheader("Planned vs Actual Progress")
        chart_data = current.assign(
            site=current["site_name"] + " (" + current["project_name"] + ")"
        ).rename(columns={
            "planned_progress": "Planned", "actual_progress": "Actual"
        })[["site", "Planned", "Actual"]].melt(
            id_vars="site",
            var_name="Progress Type",
            value_name="Progress (%)"
        )
        chart = px.bar(
            chart_data,
            x="site",
            y="Progress (%)",
            color="Progress Type",
            barmode="group",
            title="Latest Progress by Site",
            labels={"site": "Site"}
        )
        st.plotly_chart(chart, width="stretch")

        st.divider()

        # Activity details
        st.subheader("Activity Details")

        st.dataframe(
            logs[
                [
                    "log_date",
                    "project_name",
                    "site_name",
                    "activity",
                    "workers",
                    "planned_progress",
                    "actual_progress",
                    "delay_days",
                    "safety_observation"
                ]
            ],
            width="stretch",
            hide_index=True
        )

        st.divider()

        # Safety observations
        st.subheader("Safety Observations")

        for _, record in logs.iterrows():
            if record["safety_observation"]:
                st.write(
                    f"**{record['site_name']}:** "
                    f"{record['safety_observation']}"
                )


# ---------------------------------
# REGISTER VENDOR
# ---------------------------------

elif page == "Register Vendor":

    st.header("Register a New Vendor")

    with st.form("vendor_registration"):

        vendor_name = st.text_input(
            "Vendor Name",
            placeholder="Example: ABC Construction Supplies"
        )

        category = st.selectbox(
            "Vendor Category",
            [
                "Construction Materials",
                "Electrical",
                "Plumbing",
                "Civil Works",
                "Equipment Rental",
                "Transportation",
                "Safety Equipment",
                "Other"
            ]
        )

        location = st.text_input(
            "Vendor Location",
            placeholder="Example: Pune, Maharashtra"
        )

        rating = st.slider(
            "Vendor Rating",
            min_value=0.0,
            max_value=5.0,
            value=3.0,
            step=0.5
        )

        contact_email = st.text_input(
            "Contact Email",
            placeholder="vendor@example.com"
        )

        status = st.selectbox(
            "Vendor Status",
            ["Active", "Inactive", "Under Review"]
        )

        submitted = st.form_submit_button(
            "Save Vendor",
            width="stretch"
        )

        if submitted:

            if not vendor_name.strip():
                st.error("Please enter a vendor name.")

            elif not location.strip():
                st.error("Please enter the vendor location.")

            elif not contact_email.strip():
                st.error("Please enter a contact email.")

            elif not re.fullmatch(
                r"[^@\s]+@[^@\s]+\.[^@\s]+",
                contact_email.strip()
            ):
                st.error("Please enter a valid email address.")

            else:
                if add_vendor(
                    vendor_name.strip(),
                    category,
                    location.strip(),
                    rating,
                    contact_email.strip(),
                    status
                ):
                    st.success(
                        f"Vendor '{vendor_name.strip()}' "
                        "registered successfully!"
                    )
                else:
                    st.warning(
                        "A vendor with this name already exists. "
                        "Please check Vendor Records."
                    )

# ---------------------------------
# VENDOR RECORDS
# ---------------------------------

elif page == "Vendor Records":

    st.header("All Registered Vendors")

    vendors = load_vendors()

    if vendors.empty:
        st.info("No vendor records available yet.")

    else:
        st.subheader("Vendor Directory")

        st.dataframe(
            vendors[
                [
                    "vendor_id",
                    "vendor_name",
                    "category",
                    "location",
                    "rating",
                    "rating_verification",
                    "contact_email",
                    "status"
                ]
            ],
            width="stretch",
            hide_index=True
        )

        st.caption(f"Total registered vendors: {len(vendors)}")

        st.divider()
        st.subheader("Vendor Status and Rating Verification")

        for _, vendor in vendors.iterrows():
            st.write(f"**{vendor['vendor_name']}**")

            def options_with(current, choices):
                """Keep an unexpected stored value selectable."""
                return choices if current in choices else [current, *choices]

            current_verification, current_status = (
                value if isinstance(value, str) else "Not recorded"
                for value in (vendor["rating_verification"], vendor["status"])
            )
            verification_options = options_with(
                current_verification,
                ["Pending Verification", "Verified", "Not Verified"]
            )
            status_options = options_with(
                current_status, ["Active", "Inactive", "Under Review"]
            )

            selected_verification = st.selectbox(
                f"Verification status for {vendor['vendor_name']}",
                verification_options,
                index=verification_options.index(current_verification),
                key=f"verification_{vendor['vendor_id']}"
            )
            selected_status = st.selectbox(
                f"Vendor status for {vendor['vendor_name']}",
                status_options,
                index=status_options.index(current_status),
                key=f"vendor_status_{vendor['vendor_id']}"
            )

            if st.button(
                f"Save status for {vendor['vendor_name']}",
                key=f"save_verification_{vendor['vendor_id']}"
            ):
                vendor_id = int(vendor["vendor_id"])
                set_rating_verification(vendor_id, selected_verification)
                set_vendor_status(vendor_id, selected_status)
                st.success("Verification status updated.")
                st.rerun()



# ---------------------------------
# CREATE RFQ
# ---------------------------------

elif page == "Create RFQ":

    st.header("Create Request for Quotation (RFQ)")

    projects = load_projects()

    if projects.empty:
        st.warning("Please register a project before creating an RFQ.")

    else:
        with st.form("rfq_registration"):

            selected_project = st.selectbox(
                "Select Project",
                projects["project_id"].tolist(),
                format_func=lambda x: (
                    f"{x} - "
                    f"{projects.loc[projects['project_id'] == x, 'project_name'].iloc[0]}"
                )
            )

            description = st.text_area(
                "Material / Service Requirements",
                placeholder=(
                    "Example: Supply of 500 bags of cement "
                    "for foundation work"
                )
            )

            request_date = st.date_input("RFQ Request Date")

            status = st.selectbox(
                "RFQ Status",
                ["Open", "Under Evaluation", "Closed", "Awarded"]
            )

            submitted = st.form_submit_button(
                "Save RFQ",
                width="stretch"
            )

            if submitted:

                if not description.strip():
                    st.error(
                        "Please enter the material or service requirements."
                    )

                elif request_date > date.today():
                    st.error(
                        "RFQ request date cannot be in the future."
                    )

                else:
                    if add_rfq(
                        selected_project,
                        description.strip(),
                        request_date,
                        status
                    ):
                        st.success("RFQ created successfully!")
                    else:
                        st.warning(
                            "An RFQ with these requirements already exists "
                            "under the selected project."
                        )

# ---------------------------------
# RFQ RECORDS
# ---------------------------------

elif page == "RFQ Records":

    st.header("All Requests for Quotation")

    rfqs = load_rfqs()

    if rfqs.empty:
        st.info("No RFQ records available yet.")

    else:
        st.subheader("Procurement Requests")

        st.dataframe(
            rfqs[
                [
                    "rfq_id",
                    "project_name",
                    "description",
                    "request_date",
                    "status"
                ]
            ],
            width="stretch",
            hide_index=True
        )

        st.caption(f"Total RFQs created: {len(rfqs)}")


# ---------------------------------
# ENTER VENDOR QUOTATION
# ---------------------------------

elif page == "Enter Vendor Quotation":

    st.header("Enter Vendor Quotation")

    rfqs = load_rfqs()
    vendors = load_vendors()

    if rfqs.empty:
        st.warning("Please create an RFQ first.")

    elif vendors.empty:
        st.warning("Please register a vendor first.")

    else:
        with st.form("quotation_entry"):

            selected_rfq = st.selectbox(
                "Select RFQ",
                rfqs["rfq_id"].tolist(),
                format_func=lambda x: (
                    f"RFQ {x} - "
                    f"{rfqs.loc[rfqs['rfq_id'] == x, 'description'].iloc[0]}"
                )
            )

            selected_vendor = st.selectbox(
                "Select Vendor",
                vendors["vendor_id"].tolist(),
                format_func=lambda x: (
                    f"{x} - "
                    f"{vendors.loc[vendors['vendor_id'] == x, 'vendor_name'].iloc[0]}"
                )
            )

            total_amount = st.number_input(
                "Total Quotation Amount (₹)",
                min_value=1.0,
                max_value=1e12,
                value=100000.0,
                step=5000.0
            )

            delivery_days = st.number_input(
                "Delivery Time (Days)",
                min_value=1,
                max_value=36500,
                value=7,
                step=1
            )

            payment_terms = st.selectbox(
                "Payment Terms",
                [
                    "100% Advance",
                    "50% Advance, 50% on Delivery",
                    "30 Days Credit",
                    "45 Days Credit",
                    "60 Days Credit",
                    "Other"
                ]
            )

            submitted = st.form_submit_button(
                "Save Quotation",
                width="stretch"
            )

            if submitted:

                if total_amount <= 0:
                    st.error(
                        "Quotation amount must be greater than zero."
                    )

                elif delivery_days <= 0:
                    st.error(
                        "Delivery time must be greater than zero days."
                    )

                elif not payment_terms:
                    st.error("Please select payment terms.")

                else:
                    if add_quotation(
                        selected_rfq,
                        selected_vendor,
                        total_amount,
                        delivery_days,
                        payment_terms
                    ):
                        st.success(
                            "Vendor quotation saved successfully!"
                        )
                    else:
                        st.warning(
                            "This vendor has already submitted "
                            "a quotation for this RFQ."
                        )

# ---------------------------------
# QUOTATION RECORDS
# ---------------------------------

elif page == "Quotation Records":

    st.header("All Vendor Quotations")

    quotations = load_quotations()

    if quotations.empty:
        st.info("No vendor quotations available yet.")

    else:
        st.subheader("Quotation Directory")

        st.dataframe(
            quotations[
                [
                    "quotation_id",
                    "rfq_id",
                    "rfq_description",
                    "vendor_name",
                    "total_amount",
                    "delivery_days",
                    "payment_terms"
                ]
            ],
            width="stretch",
            hide_index=True
        )

        st.caption(
            f"Total quotations received: {len(quotations)}"
        )

        st.divider()
        st.subheader("Remove a Quotation")
        st.caption("Entered a wrong figure? Remove the quotation, then enter it again.")
        selected_quotation = st.selectbox(
            "Select the quotation to remove",
            quotations["quotation_id"].tolist(),
            format_func=lambda x: (
                "ID {quotation_id} - RFQ {rfq_id} - {vendor_name} - "
                "₹{total_amount:,.2f}"
            ).format(**quotations[quotations["quotation_id"] == x].iloc[0])
        )
        confirm_removal = st.checkbox(
            "I confirm that I want to remove this quotation permanently.",
            key=f"confirm_removal_{selected_quotation}"
        )
        if st.button("Remove Selected Quotation", type="primary"):
            if confirm_removal:
                delete_quotation(selected_quotation)
                st.rerun()
            else:
                st.warning("Please confirm before removing.")

elif page == "Quotation Comparison":
    st.header("Vendor Quotation Comparison")
    st.write("Compare vendor quotations for each Request for Quotation (RFQ).")

    quotations = load_quotations()

    if quotations.empty:
        st.info("No quotations available yet. Add vendor quotations first.")

    else:
        rfq_options = quotations[
            ["rfq_id", "rfq_description"]
        ].drop_duplicates()

        selected_rfq = st.selectbox(
            "Select an RFQ",
            options=rfq_options["rfq_id"].tolist(),
            format_func=lambda x: (
                f"RFQ {x} - "
                f"{rfq_options.loc[rfq_options['rfq_id'] == x, 'rfq_description'].iloc[0]}"
            )
        )

        comparison = quotations[
            quotations["rfq_id"] == selected_rfq
        ].copy()

        comparison = comparison.sort_values("total_amount")

        st.subheader("Quotation Summary")

        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric(
                "Number of quotations",
                len(comparison)
            )

        with col2:
            st.metric(
                "Lowest quotation",
                f"₹{comparison['total_amount'].min():,.0f}"
            )

        with col3:
            st.metric(
                "Fastest delivery",
                (
                    "Not recorded" if comparison["delivery_days"].isna().all()
                    else f"{int(comparison['delivery_days'].min())} days"
                )
            )

        st.subheader("Vendor Price Comparison")

        chart = px.bar(
            comparison,
            x="vendor_name",
            y="total_amount",
            color="vendor_name",
            title="Quotation Amount by Vendor",
            labels={
                "vendor_name": "Vendor",
                "total_amount": "Quotation Amount (₹)"
            }
        )

        st.plotly_chart(chart, width="stretch")

        st.subheader("Detailed Comparison")

        st.dataframe(
            comparison[
                [
                    "vendor_name",
                    "total_amount",
                    "delivery_days",
                    "payment_terms"
                ]
            ],
            width="stretch",
            hide_index=True
        )

        if len(comparison) == 1:
            st.info(
                "Only one quotation is available for this RFQ. "
                "Add more vendor quotations to compare competing offers."
            )
        else:
            st.success(
                "Quotations are sorted from lowest to highest price. "
                "Consider delivery time and payment terms before selecting a vendor."
            )

elif page == "Procurement Insights":

    st.header("Procurement Insights Dashboard")
    st.write("Analyse vendor quotations and procurement opportunities.")

    quotations = load_quotations()

    if quotations.empty:
        st.info("No quotations available. Add quotations to view insights.")

    else:
        rfq_summary = summarise_rfqs(quotations)
        vendor_summary = summarise_vendors(quotations)
        competing = rfq_summary[rfq_summary["quotations"] > 1]

        col1, col2 = st.columns(2)
        col3, col4 = st.columns(2)
        col1.metric("Quotations Received", len(quotations))
        col2.metric("Vendors Quoting", quotations["vendor_id"].nunique())
        col3.metric("RFQs with Quotations", quotations["rfq_id"].nunique())
        col4.metric("RFQs with Competing Quotations", len(competing))

        st.divider()
        st.subheader("Price Difference by RFQ")
        st.caption(
            "Prices are compared only within the same RFQ, because different "
            "RFQs ask for different things. A difference is not a confirmed "
            "saving: scope, quality, delivery and payment terms may differ."
        )

        if competing.empty:
            st.info("No RFQ has two or more quotations to compare yet.")
        else:
            chart_data = competing.assign(
                rfq="RFQ " + competing["rfq_id"].astype(str)
            ).rename(columns={"lowest": "Lowest", "highest": "Highest"}).melt(
                id_vars="rfq",
                value_vars=["Lowest", "Highest"],
                var_name="Quotation",
                value_name="Amount (₹)"
            )
            chart = px.bar(
                chart_data,
                x="rfq",
                y="Amount (₹)",
                color="Quotation",
                barmode="group",
                title="Lowest and Highest Quotation for Each RFQ",
                labels={"rfq": "RFQ"}
            )
            st.plotly_chart(chart, width="stretch")

        st.dataframe(
            rfq_summary.rename(columns={
                "rfq_id": "RFQ",
                "rfq_description": "Description",
                "quotations": "Quotations",
                "lowest": "Lowest (₹)",
                "highest": "Highest (₹)",
                "difference": "Difference (₹)"
            }),
            width="stretch",
            hide_index=True
        )

        st.divider()
        st.subheader("Vendor Summary")
        st.dataframe(
            vendor_summary.rename(columns={
                "vendor_name": "Vendor",
                "quotation_count": "Quotations",
                "times_lowest": "Times lowest among competitors"
            }),
            width="stretch",
            hide_index=True
        )


# ---------------------------------
# PROCUREMENT RECOMMENDATION
# ---------------------------------

elif page == "Procurement Recommendation":

    st.header("Procurement Recommendation Engine")
    st.write(
        "Rank vendor quotations using price, delivery speed "
        "and vendor ratings."
    )

    quotations = load_quotations()

    if quotations.empty:
        st.info("Add vendor quotations before generating recommendations.")

    else:
        rfq_options = quotations[
            ["rfq_id", "rfq_description"]
        ].drop_duplicates()

        selected_rfq = st.selectbox(
            "Select an RFQ",
            options=rfq_options["rfq_id"].tolist(),
            format_func=lambda x: (
                f"RFQ {x} - "
                f"{rfq_options.loc[rfq_options['rfq_id'] == x, 'rfq_description'].iloc[0]}"
            )
        )

        comparison = quotations[
            quotations["rfq_id"] == selected_rfq
        ].copy()

        st.subheader("Set Evaluation Priorities")
        st.write("Adjust the importance of each factor.")

        col1, col2, col3 = st.columns(3)

        with col1:
            price_weight = st.slider("Price importance", 0, 100, 50)

        with col2:
            delivery_weight = st.slider("Delivery importance", 0, 100, 30)

        with col3:
            rating_weight = st.slider(
                "Vendor rating importance", 0, 100, 20
            )

        demo_mode = st.checkbox(
            "Use Synthetic Demo Mode (fictional vendor ratings)",
            value=False,
            help=(
                "Allows recommendations using fictional sample ratings. "
                "This does not verify real vendor ratings."
            )
        )
        total_weight = price_weight + delivery_weight + rating_weight

        if total_weight == 0:
            st.warning("Please assign importance to at least one factor.")

        else:
            result = rank_quotations(
                comparison, price_weight, delivery_weight, rating_weight, demo_mode
            )

            if not result["excluded"].empty:
                st.warning(
                    "Not ranked, because the vendor is not Active: "
                    + ", ".join(
                        f"{row.vendor_name} ({row.vendor_status if isinstance(row.vendor_status, str) else 'no status'})"
                        for row in result["excluded"].itertuples()
                    )
                )

            if not result["invalid"].empty:
                st.error(
                    "Some quotations have invalid prices or delivery periods: "
                    + ", ".join(result["invalid"]["vendor_name"])
                    + ". Remove them in Quotation Records and enter them again."
                )

            elif not result["blocked"].empty:
                if demo_mode:
                    st.warning(
                        "Some vendor ratings are missing or invalid. "
                        "Demo Mode cannot bypass invalid ratings."
                    )
                else:
                    st.warning(
                        "Some vendors have missing, invalid, or "
                        "unverified ratings. A reliable recommendation "
                        "cannot be generated yet. Verify the ratings in "
                        "Vendor Records, or set the rating importance to 0."
                    )
                st.dataframe(
                    result["blocked"][
                        ["vendor_name", "vendor_rating", "rating_verification"]
                    ],
                    width="stretch",
                    hide_index=True
                )

            elif result["ranked"].empty:
                st.info("No quotation from an Active vendor is available for this RFQ.")

            else:
                    comparison = result["ranked"]
                    leaders = result["leaders"]
                    winner = comparison.iloc[0]
                    best_score = f"{winner['recommendation_score']:.1f}/100"

                    if demo_mode:
                        st.warning(
                            "DEMO MODE: Recommendations use fictional "
                            "sample vendor ratings. These ratings are "
                            "not independently verified."
                        )

                    st.divider()
                    st.subheader("Vendor Recommendation Ranking")

                    if len(comparison) == 1:
                        st.info(
                            f"Only one quotation can be ranked: {winner['vendor_name']}. "
                            "There is nothing to compare it with, so this is not "
                            "a recommendation."
                        )
                    elif len(leaders) > 1:
                        st.info(
                            f"Tie at {best_score}: {', '.join(leaders)}. The chosen "
                            "priorities do not separate these vendors. Compare scope, "
                            "quality and payment terms."
                        )
                    else:
                        st.success(
                            f"Highest-ranked vendor: {winner['vendor_name']} "
                            f"with a score of {best_score}"
                        )

                    st.subheader(f"Score Details: {winner['vendor_name']}")

                    col1, col2, col3 = st.columns(3)

                    with col1:
                        st.metric(
                            "Quotation Amount",
                            f"₹{winner['total_amount']:,.0f}"
                        )

                    with col2:
                        st.metric(
                            "Delivery Time",
                            f"{int(winner['delivery_days'])} days"
                        )

                    with col3:
                        st.metric(
                            "Vendor Rating",
                            f"{winner['vendor_rating']:.1f}/5"
                        )

                    st.markdown("**Evaluation breakdown**")

                    st.write(
                        f"- Price performance: {winner['price_score']:.1f}/100"
                    )
                    st.write(
                        f"- Delivery performance: {winner['delivery_score']:.1f}/100"
                    )
                    st.write(
                        f"- Vendor rating performance: {winner['rating_score']:.1f}/100"
                    )

                    if len(comparison) > 1 and len(leaders) == 1:
                        runner_up = comparison.iloc[1]

                        st.markdown(
                            "**Comparison with the second-ranked vendor**"
                        )

                        price_difference = (
                            winner["total_amount"] - runner_up["total_amount"]
                        )

                        delivery_difference = (
                            winner["delivery_days"] - runner_up["delivery_days"]
                        )

                        st.write(
                            f"- Price difference: ₹{abs(price_difference):,.0f} "
                            f"({'more expensive' if price_difference > 0 else 'cheaper' if price_difference < 0 else 'the same price'})."
                        )

                        st.write(
                            f"- Delivery difference: "
                            f"{abs(int(delivery_difference))} days "
                            f"({'slower' if delivery_difference > 0 else 'faster' if delivery_difference < 0 else 'the same delivery time'})."
                        )

                        st.write(
                            f"- Score advantage: "
                            f"{winner['recommendation_score'] - runner_up['recommendation_score']:.1f} points."
                        )

                    st.dataframe(
                        comparison[
                            [
                                "vendor_name",
                                "total_amount",
                                "delivery_days",
                                "vendor_rating",
                                "price_score",
                                "delivery_score",
                                "rating_score",
                                "recommendation_score"
                            ]
                        ].round(2),
                        width="stretch",
                        hide_index=True
                    )

                    st.subheader("Overall Vendor Scores")

                    chart = px.bar(
                        comparison,
                        x="vendor_name",
                        y="recommendation_score",
                        color="vendor_name",
                        title="Weighted Vendor Recommendation Score",
                        labels={
                            "vendor_name": "Vendor",
                            "recommendation_score": "Score (out of 100)"
                        }
                    )

                    st.plotly_chart(
                        chart,
                        width="stretch"
                    )

                    st.info(
                        "The ranking is a decision-support tool, not an "
                        "automatic vendor selection. Verify quality, scope, "
                        "eligibility and payment terms before making a "
                        "procurement decision."
                    )




# ---------------------------------
# PROCUREMENT AI ASSISTANT
# ---------------------------------

elif page == "Procurement AI Assistant":

    st.header("Procurement AI Assistant")
    st.write(
        "Ask questions about vendor quotations using information "
        "retrieved from the UrbanOps AI database."
    )

    try:
        rfqs = get_available_rfqs()

        if not rfqs:
            st.info("No RFQs are available. Create an RFQ first.")
        else:
            rfq_options = {
                f"RFQ {item['rfq_id']} - {item['description']} "
                f"({item['project_name']})": item["rfq_id"]
                for item in rfqs
            }

            selected_label = st.selectbox(
                "Select a Request for Quotation",
                list(rfq_options.keys())
            )
            selected_rfq_id = rfq_options[selected_label]

            question = st.text_area(
                "Ask a procurement question",
                placeholder=(
                    "Example: Which vendor has the lowest quotation, "
                    "and what payment or verification issues should "
                    "management review?"
                ),
                height=100
            )

            source_context = get_rfq_context(selected_rfq_id)
            with st.expander("View database information supplied to the AI"):
                st.text(source_context)

            has_quotations = "Quotation ID:" in source_context
            if not has_quotations:
                st.info("This RFQ has no quotations yet. Add quotations before asking the AI.")

            if st.button(
                "Ask Procurement AI", type="primary", disabled=not has_quotations
            ):
                # Clear the previous answer first, so it cannot be mistaken for a new one.
                st.session_state.pop("ai_result", None)
                if not question.strip():
                    st.warning("Please enter a question.")
                else:
                    try:
                        api_key = st.secrets["GEMINI_API_KEY"]
                    except (KeyError, FileNotFoundError):
                        st.error(
                            "GEMINI_API_KEY was not found. Add it to "
                            ".streamlit/secrets.toml and restart the app."
                        )
                    else:
                        try:
                            with st.spinner("Reviewing live procurement records..."):
                                answer = generate_procurement_answer(
                                    question, source_context, api_key
                                )
                            st.session_state["ai_result"] = {
                                "rfq_id": selected_rfq_id,
                                "question": question.strip(),
                                "context": source_context,
                                "answer": answer,
                            }
                        except Exception as error:
                            st.error(f"AI analysis was not completed: {error}")

            # Kept in the session, so downloading the report does not lose the answer.
            result = st.session_state.get("ai_result")
            if result and result["rfq_id"] == selected_rfq_id:
                if result["context"] != source_context:
                    st.warning(
                        "The records have changed since this answer was generated. "
                        "Ask again before relying on it."
                    )

                answer, checked_context = result["answer"], result["context"]
                checks = run_all_checks(answer, checked_context)

                if checks["passed"]:
                    st.success(
                        "Every claim the app could detect matches the records. "
                        "Other statements are not checked."
                    )
                else:
                    failed = [name for name, ok in checks["summary"].items() if not ok]
                    st.error(
                        "Do not rely on this answer yet. Needs review: "
                        + "; ".join(failed) + "."
                    )
                    problems = failed_claims(checks)
                    if problems:
                        st.markdown("**Check these points against the records:**")
                        st.markdown("\n".join(
                            f"- {without_images(problem)}" for problem in problems
                        ))

                st.subheader("AI Assistant Response")
                st.caption(f"Question: {result['question']}")
                st.markdown(without_images(answer))
                st.caption(
                    "AI-generated decision support based on the "
                    "selected RFQ's database records. Verify source "
                    "documents and vendor credentials before acting."
                )

                st.caption(
                    validate_quotation_references(answer, checked_context)["message"]
                )
                for title, rows in (
                    ("Quotation Fact Verification", checks["facts"]),
                    ("Narrative Claim Verification", checks["narrative"]),
                    ("Numerical Claim Verification", checks["numerical"]),
                ):
                    st.subheader(title)
                    # Mixed numbers and text cannot share a column, so show text.
                    st.dataframe(
                        pd.DataFrame(rows).astype("string").fillna(""),
                        width="stretch",
                        hide_index=True
                    )

                try:
                    report_pdf = generate_ai_procurement_report_pdf(
                        selected_rfq_id, result["question"],
                        checked_context, answer, checks
                    )
                    st.download_button(
                        "Download AI Procurement Decision Report (PDF)",
                        data=report_pdf,
                        file_name=f"urbanops_ai_procurement_rfq_{selected_rfq_id}.pdf",
                        mime="application/pdf",
                        width="stretch"
                    )
                except Exception as report_error:
                    st.error(f"Could not generate the AI PDF report: {report_error}")

    except Exception as error:
        st.error(f"Could not retrieve procurement records: {error}")


# ---------------------------------
# DOCUMENT INTELLIGENCE
# ---------------------------------

elif page == "Document Intelligence":

    st.header("AI Document Intelligence")

    st.write(
        "Upload project and procurement PDF documents "
        "to extract and review their text."
    )

    uploaded_file = st.file_uploader(
        "Upload a PDF document",
        type=["pdf"]
    )

    if uploaded_file is not None:

        try:
            pdf_bytes = uploaded_file.getvalue()
            page_texts, failed_pages = read_pdf(pdf_bytes)
            st.success("PDF uploaded successfully!")
            st.write(f"**Number of pages:** {len(page_texts)}")

            extracted_text = "".join(
                f"\n\n--- Page {number} ---\n\n{page_text}"
                for number, page_text in enumerate(page_texts, start=1)
            )
            has_text = has_readable_text(page_texts)
            empty_pages = [
                number for number, page_text in enumerate(page_texts, start=1)
                if not page_text.strip()
            ]

            if has_text and empty_pages:
                st.warning(
                    f"No text could be read from page(s) "
                    f"{', '.join(map(str, empty_pages))}. They may be scanned "
                    "images. Anything on them is missing from the results below."
                )

            if has_text:

                # Extract project information
                st.subheader("Automatically Extracted Information")

                extracted_information = extract_project_information(
                    extracted_text
                )

                if extracted_information:
                    information_df = pd.DataFrame(
                        list(extracted_information.items()),
                        columns=["Field", "Extracted Value"]
                    )

                    st.dataframe(
                        information_df,
                        width="stretch",
                        hide_index=True
                    )
                else:
                    st.warning(
                        "No matching project information was found."
                    )

                # Extract vendor quotations
                st.subheader("Automatically Extracted Vendor Quotations")

                vendor_quotations, unread_lines = read_vendor_quotations(
                    extracted_text
                )

                if vendor_quotations:
                    quotations_df = pd.DataFrame(
                        vendor_quotations
                    )

                    st.dataframe(
                        quotations_df,
                        width="stretch",
                        hide_index=True
                    )
                else:
                    st.info(
                        "No vendor quotations could be read from this document. "
                        "Quotations are looked for under a heading such as "
                        "'Vendor Quotations'."
                    )

                if unread_lines:
                    st.warning(
                        f"{len(unread_lines)} line(s) in the quotation section "
                        "could not be read with confidence, for example because "
                        "of another currency, extra columns or an unclear "
                        "delivery period. Check them in the original PDF."
                    )
                    st.dataframe(
                        pd.DataFrame({"Lines not read": unread_lines}),
                        width="stretch",
                        hide_index=True
                    )

                # Rule-based procurement risk analysis
                if vendor_quotations:
                    st.divider()
                    st.subheader("Procurement Risk Analysis")
                    st.caption(
                        "Rule-based review flags based on extracted text. "
                        "These are not verified findings and require human review."
                    )

                    risk_observations = analyze_procurement_risks(
                        vendor_quotations,
                        extracted_information,
                        unread_lines
                    )

                    risk_summary = calculate_procurement_risk_score(risk_observations)
                    score_col, level_col, high_col, review_col = st.columns(4)
                    score_col.metric("Procurement Risk Score", f"{risk_summary['score']}/100")
                    level_col.metric("Overall Risk Level", risk_summary["level"])
                    high_col.metric("High-priority flags", risk_summary["high_count"])
                    review_col.metric("Review flags", risk_summary["review_count"])
                    st.progress(risk_summary["score"] / 100)
                    st.caption(
                        "Scoring method: High-priority flag = 30 points; "
                        "Review flag = 10 points; maximum = 100. "
                        "Low: 0–10, Medium: 20–40, High: 50–100. "
                        "Flags for every vendor are added together, so documents "
                        "with more vendors tend to score higher."
                    )
                    st.write(risk_summary["explanation"])

                    if risk_observations:
                        st.dataframe(
                            pd.DataFrame(risk_observations),
                            width="stretch",
                            hide_index=True
                        )
                    else:
                        st.info(
                            "No rule-based review flags were generated "
                            "from the extracted fields. The score is not proof of zero risk."
                        )

                    st.info(
                        "Verify quotation scope, taxes, product specifications, "
                        "vendor credentials, delivery feasibility and "
                        "contractual terms before making a procurement decision."
                    )

                    st.subheader("Download Management Decision Report")
                    st.caption(
                        "Creates a PDF containing extracted project details, vendor quotations, "
                        "the risk score and findings requiring review."
                    )
                    try:
                        report_pdf = generate_procurement_decision_report_pdf(
                            extracted_information,
                            vendor_quotations,
                            risk_observations,
                            risk_summary
                        )
                        st.download_button(
                            "Download Procurement Decision Report (PDF)",
                            data=report_pdf,
                            file_name="urbanops_procurement_decision_report.pdf",
                            mime="application/pdf",
                            width="stretch"
                        )
                    except ImportError:
                        st.warning(
                            "PDF report generation needs ReportLab. Install it in your "
                            "UrbanOps virtual environment with: pip install reportlab"
                        )
                    except Exception as report_error:
                        st.error(f"Could not generate the PDF report: {report_error}")

                # Review and import extracted quotations
                if vendor_quotations:

                    st.divider()
                    st.subheader("Review and Import Quotations")

                    vendors = load_vendors()
                    rfqs = load_rfqs()

                    if vendors.empty:
                        st.warning(
                            "Register vendors before importing quotations."
                        )

                    elif rfqs.empty:
                        st.warning(
                            "Create an RFQ before importing quotations."
                        )

                    else:
                        vendor_ids = vendors["vendor_id"].tolist()
                        vendor_names = vendors["vendor_name"].tolist()
                        selected_vendors = []

                        with st.form("import_extracted_quotations"):

                            rfq_options = rfqs["rfq_id"].tolist()

                            selected_rfq = st.selectbox(
                                "Select the RFQ for these quotations",
                                rfq_options,
                                format_func=lambda x: (
                                    f"RFQ {x} - "
                                    f"{rfqs.loc[rfqs['rfq_id'] == x, 'description'].iloc[0]}"
                                )
                            )

                            st.caption(
                                "Check every vendor match before confirming. "
                                "Unmatched names are left unselected."
                            )

                            for index, quotation in enumerate(
                                vendor_quotations
                            ):

                                exact_match = [
                                    i for i, name in enumerate(vendor_names)
                                    if name.strip().lower()
                                    == quotation["Vendor Name"].strip().lower()
                                ]

                                default_index = (
                                    exact_match[0] + 1 if exact_match else 0
                                )

                                st.write(
                                    f"**Extracted vendor: "
                                    f"{quotation['Vendor Name']}**"
                                )

                                vendor_options = [None] + vendor_ids

                                selected_vendor = st.selectbox(
                                    "Match to registered vendor",
                                    vendor_options,
                                    index=default_index,
                                    format_func=lambda x: (
                                        "— Select a registered vendor —"
                                        if x is None
                                        else vendors.loc[
                                            vendors["vendor_id"] == x,
                                            "vendor_name"
                                        ].iloc[0]
                                    ),
                                    key=(
                                        f"import_vendor_{uploaded_file.file_id}_{index}"
                                    )
                                )

                                selected_vendors.append(selected_vendor)

                            confirm_import = st.form_submit_button(
                                "Confirm and Import Quotations",
                                width="stretch"
                            )

                        if confirm_import:

                            if any(
                                vendor_id is None
                                for vendor_id in selected_vendors
                            ):
                                st.error(
                                    "Import not started. Please match every "
                                    "extracted vendor to a registered vendor."
                                )

                            elif len(set(selected_vendors)) < len(selected_vendors):
                                st.error(
                                    "Import not started. Two extracted quotations "
                                    "are matched to the same registered vendor."
                                )

                            else:
                                import_results = []

                                for quotation, vendor_id in zip(
                                    vendor_quotations,
                                    selected_vendors,
                                    strict=True
                                ):

                                    try:
                                        saved = add_quotation(
                                            selected_rfq,
                                            vendor_id,
                                            quotation["Quotation Amount (INR)"],
                                            quotation["Delivery Period (Days)"],
                                            quotation["Payment Terms"]
                                        )

                                        if saved:
                                            status = "Imported successfully"
                                        else:
                                            status = (
                                                "Skipped — quotation already "
                                                "exists for this RFQ and vendor"
                                            )

                                    except sqlite3.Error as error:
                                        status = f"Failed — {error}"

                                    import_results.append({
                                        "Vendor": quotation["Vendor Name"],
                                        "Quotation Amount (INR)": (
                                            quotation["Quotation Amount (INR)"]
                                        ),
                                        "Delivery (Days)": (
                                            quotation["Delivery Period (Days)"]
                                        ),
                                        "Import Result": status
                                    })

                                results_df = pd.DataFrame(import_results)
                                st.subheader("Quotation Import Results")
                                st.dataframe(
                                    results_df,
                                    width="stretch",
                                    hide_index=True
                                )

                                imported_count = sum(
                                    result["Import Result"]
                                    == "Imported successfully"
                                    for result in import_results
                                )
                                skipped_count = sum(
                                    result["Import Result"].startswith("Skipped")
                                    for result in import_results
                                )
                                failed_count = sum(
                                    result["Import Result"].startswith("Failed")
                                    for result in import_results
                                )

                                col1, col2, col3 = st.columns(3)
                                col1.metric("Imported", imported_count)
                                col2.metric("Skipped", skipped_count)
                                col3.metric("Failed", failed_count)

                                if failed_count:
                                    st.error(
                                        "One or more quotations could not be "
                                        "imported. Review the results above."
                                    )
                                elif skipped_count and not imported_count:
                                    st.info(
                                        "No new records were created. All "
                                        "selected quotations already existed."
                                    )
                                else:
                                    st.success(
                                        "Quotation import process completed."
                                    )


                # Display extracted text
                st.subheader("Extracted Document Text")

                st.text_area(
                    "Document contents",
                    value=extracted_text,
                    height=400
                )

                st.download_button(
                    "Download Extracted Text",
                    data=extracted_text,
                    file_name="extracted_document.txt",
                    mime="text/plain"
                )

            else:
                st.warning(
                    "No readable text was found. This PDF may contain scanned "
                    "images, and text recognition (OCR) is not available."
                )

        except ValueError as error:
            st.error(f"Could not read this PDF: {error}")
