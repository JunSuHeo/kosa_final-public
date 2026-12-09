package com.mes.acceptance;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;
import java.time.LocalDate;
import java.util.List;
import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;
@SpringBootTest(properties = {"management.health.redis.enabled=false", "spring.autoconfigure.exclude=org.springframework.boot.data.redis.autoconfigure.DataRedisReactiveAutoConfiguration"})
@Transactional
class StaffNumberAcceptanceTest {
 @MockitoBean RedisConnectionFactory redis;
 @Autowired WebApplicationContext context;
 @Autowired JdbcTemplate jdbc;
 MockMvc mvc;
 @BeforeEach void setup() {
  mvc = MockMvcBuilders.webAppContextSetup(context).build();
  SecurityContextHolder.getContext().setAuthentication(new UsernamePasswordAuthenticationToken("test", "", List.of(new SimpleGrantedAuthority("ROLE_ADMIN"))));
 }
 @AfterEach void clear() { SecurityContextHolder.clearContext(); }
 String create(String name) throws Exception {
  String date = "2024-05-01";
  String proposed = mvc.perform(get("/api/staff/next-no").param("joinDate", date)).andExpect(status().isOk()).andReturn().getResponse().getContentAsString();
  mvc.perform(post("/api/staff/save").contentType(MediaType.APPLICATION_JSON).content("[{\"staffName\":\""+name+"\",\"staffNo\":\""+proposed+"\",\"joinDate\":\""+date+"\"}]")).andExpect(status().isOk());
  return jdbc.queryForObject("select staff_no from mes_staffinfo_tb where staff_nm = ?", String.class, name);
 }
 @Test void generatedNumberStartsWithJoinYear() throws Exception {
  assertThat(create("accept-one")).matches("^[^0-9]*2024.+");
 }
 @Test void twoNewStaffGetDistinctNumbers() throws Exception {
  String a = create("accept-two"); String b = create("accept-three");
  assertThat(a).isNotEqualTo(b);
 }
}
