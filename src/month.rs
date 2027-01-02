use std::{fmt, ops::RangeInclusive};

use chrono::{Datelike, NaiveDate, Weekday};

/// A month made of whole weeks: each week belongs to the month its Sunday falls in.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct InvoiceMonth {
    first_of_calendar_month: NaiveDate,
}

impl InvoiceMonth {
    /// Returns `None` for dates at the very end of the supported calendar.
    pub fn find(date: NaiveDate) -> Option<Self> {
        let sunday = date.week(Weekday::Mon).checked_last_day()?;
        Some(Self { first_of_calendar_month: sunday.with_day(1)? })
    }

    /// Returns the days from the first Monday to the last Sunday.
    pub fn find_days(self) -> Option<RangeInclusive<NaiveDate>> {
        let first = self.first_of_calendar_month.week(Weekday::Mon).checked_first_day()?;
        let next_month = self.first_of_calendar_month.checked_add_months(chrono::Months::new(1))?;
        let last = next_month.week(Weekday::Mon).checked_first_day()?.pred_opt()?;
        Some(first..=last)
    }

    pub fn get_first_of_calendar_month(self) -> NaiveDate {
        self.first_of_calendar_month
    }

    /// Returns the last day of the calendar month, which can be after the last Sunday.
    pub fn find_end_of_calendar_month(self) -> Option<NaiveDate> {
        self.first_of_calendar_month.checked_add_months(chrono::Months::new(1))?.pred_opt()
    }

    /// Writes the month for people, such as `September 2026`.
    pub fn format_long(self) -> String {
        self.first_of_calendar_month.format("%B %Y").to_string()
    }
}

/// Formats as `mm-yy`.
impl fmt::Display for InvoiceMonth {
    fn fmt(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
        write!(formatter, "{}", self.first_of_calendar_month.format("%m-%y"))
    }
}

#[cfg(test)]
mod tests {
    use chrono::Days;

    use super::*;

    fn build_date(year: i32, month: u32, day: u32) -> NaiveDate {
        NaiveDate::from_ymd_opt(year, month, day).unwrap()
    }

    /// Walks day by day through the definition: from the 1st back to a Monday, and from the last day back to a Sunday.
    fn walk_to_days(year: i32, month: u32) -> RangeInclusive<NaiveDate> {
        let walk_back = |from: NaiveDate, to: Weekday| {
            std::iter::successors(Some(from), NaiveDate::pred_opt).find(|day| day.weekday() == to).unwrap()
        };
        let first = build_date(year, month, 1);
        let last = first.iter_days().take_while(|day| day.month() == month).last().unwrap();
        walk_back(first, Weekday::Mon)..=walk_back(last, Weekday::Sun)
    }

    #[test]
    fn runs_from_monday_to_sunday() {
        for (month, first, last) in [
            (9, build_date(2026, 8, 31), build_date(2026, 9, 27)),
            (10, build_date(2026, 9, 28), build_date(2026, 10, 25)),
            (6, build_date(2026, 6, 1), build_date(2026, 6, 28)),
        ] {
            let found = InvoiceMonth::find(build_date(2026, month, 15)).unwrap();
            assert_eq!(found.find_days(), Some(first..=last));
        }
    }

    #[test]
    fn puts_every_day_for_two_centuries_in_the_month_that_contains_it() {
        for day in build_date(1950, 1, 1).iter_days().take_while(|day| day.year() < 2150) {
            let month = InvoiceMonth::find(day).unwrap();
            let first = month.first_of_calendar_month;
            assert_eq!(month.find_days(), Some(walk_to_days(first.year(), first.month())));
            assert!(month.find_days().unwrap().contains(&day), "{day}");
        }
    }

    #[test]
    fn leaves_no_gap_or_overlap_between_months() {
        let mut month = InvoiceMonth::find(build_date(1950, 1, 15)).unwrap();
        for _ in 0..2400 {
            let next_day = *month.find_days().unwrap().end() + Days::new(1);
            let next = InvoiceMonth::find(next_day).unwrap();
            assert_eq!(*next.find_days().unwrap().start(), next_day);
            assert!(next > month);
            month = next;
        }
    }

    #[test]
    fn writes_short_and_long_names() {
        let month = InvoiceMonth::find(build_date(2026, 8, 31)).unwrap();
        assert_eq!((month.to_string().as_str(), month.format_long().as_str()), ("09-26", "September 2026"));
    }

    #[test]
    fn handles_the_ends_of_the_calendar() {
        assert_eq!(InvoiceMonth::find(NaiveDate::MAX), None);
        assert_eq!(InvoiceMonth::find(NaiveDate::MIN).and_then(InvoiceMonth::find_days), None);
    }
}
